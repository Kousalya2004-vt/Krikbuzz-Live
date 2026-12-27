# Krikbuzz Live — Architecture

A live cricket match centre: a ball simulator writes every delivery to SQLite, a WebSocket hub fans each ball out to every connected fan, and the React client renders the scoreboard, ball-by-ball feed, predictions, leaderboard, chat and "Ask the match" in real time.

## System diagram

```
                        +---------------------------------------------+
                        |              Browser (React 19)              |
                        |  Scoreboard · Ball feed · Predictions ·      |
                        |  Leaderboard · Fan chat · Ask the match      |
                        +------------------+--------------------------+
                          REST /api/*     |      WebSocket /ws
                                          v
+-----------------------------------------------------------------------------+
|                     FastAPI app (backend/main.py)                           |
|                                                                             |
|  REST routes            Auth (auth.py)          Chat moderation (ai.py)     |
|  Matches / balls        signup, login,          rules first, LLM second     |
|  Predictions            HS256 bearer token      Ask the match (grounded)    |
|  Leaderboard            roles: fan | admin      Innings summary (G2)        |
|  Reminders / rankings                                                       |
|                                                                             |
|  Hub (hub.py)  <-------- ball events --------  Simulator (simulator.py)     |
|  per-socket asyncio.Queue                      asyncio task, one ball       |
|  optional Redis pub/sub                        every 2.5 s, loops forever   |
|                                                                             |
|  Stats (stats.py)   facts, scorecard snapshots, scoring, leaderboard        |
+-----------------------------------+-----------------------------------------+
                                    |
                                    v
                        +-----------------------------+
                        |  db.py: SQLite (default) or    |
                        |  PostgreSQL / Neon (DATABASE_URL) |
                        |  users, matches, balls,        |
                        |  predictions, chat_messages,   |
                        |  innings_summaries             |
                        +-----------------------------+
```

Optional scale-out: when `REDIS_URL` is set, every API instance publishes ball events to one Redis channel and each instance delivers them to its own sockets. Only one instance runs the simulator (`SIMULATOR_ENABLED=0` on the others).

## Data model

| Table | Key | Main columns | Notes |
| --- | --- | --- | --- |
| `users` | `id` | email (unique), name, password_hash, role | pbkdf2-sha256 hash; role `fan` or `admin`, checked on the server |
| `matches` | `id` | name, status (`live`/`upcoming`/`completed`), venue, teams, `loop`, start_time, result, series, match_type | `loop` counts simulator loop restarts |
| `balls` | `(match_id, seq)` | loop, innings, over (0-based), ball_in_over, legal, runs, bat_runs, extras, extra_type, wicket, wicket_type, dismissed, batter, non_striker, bowler, over_label, commentary, commentary_source, scorecard (JSON snapshot), innings_ended, match_ended, created_at | `seq` increases by 1 per match across overs, innings and loops |
| `predictions` | unique `(match_id, loop, user_id, innings, over)` | bucket (0/1/2), score, scored | one pick per fan per over; `scored` stops double scoring |
| `chat_messages` | `id` | match_id, user_id, name, text, created_at | rate limit counted from this table |
| `innings_summaries` | `id` | match_id, loop, innings, text, highlights (JSON), source | one per innings; 3 highlights |

## Live ball flow

1. **Simulator** (`simulator.py`) is the single writer. It keeps in-memory innings state and produces one delivery every `SIM_INTERVAL_SECONDS` (default 2.5 s, must stay ≤ 3 s).
2. In one `BEGIN IMMEDIATE` transaction it stores the ball row with `scorecard` snapshot and a strictly increasing `seq`.
3. It publishes the ball event to the hub. Every socket queue gets the same JSON.
4. If an LLM is configured, a background task asks for one commentary line from the ball fields only, validates it (word count, single line, every number must exist in the ball JSON) and broadcasts a `commentary` update for that `seq`. The feed never waits for it.
5. When an over ends, predictions for that over are scored and `predictions_scored` is broadcast. When an innings ends, an innings summary is stored and broadcast (`innings_summary`).

### Reconnect replay

- On connect the socket subscribes to the match hub **first**, then reads `seq > since` from SQLite and sends missed balls in order.
- Live balls that arrive during replay wait in the socket queue; after replay they are sent skipping `seq <= lastSent`. No gap, no duplicate.
- The browser stores `lastSeq` in a ref and reconnects with `since=lastSeq` using backoff (0.5 s → 5 s). After a page reload it uses `recentBalls` and `lastSeq` from `GET /api/matches/:id`.

## Predictions

- `nextOver = ceil(legalBalls / 6)` from the current innings; the UI shows `over + 1`.
- A pick for an over that has started, for another innings, or a second pick for the same over returns `409`.
- Scoring after the over: runs in the over map to bucket 0 (0–5), 1 (6–10) or 2 (11+). Exact = 10 points, adjacent = 3, else 0. Rows are marked `scored=1`.
- Leaderboard: `SUM(score)` per user for the match; tie-break by exact picks, then earliest pick.

## Chat and moderation

- `POST /api/matches/:id/chat` needs a bearer token, trims text, caps at 300 characters.
- Rate limit: 5 messages per 10 seconds per user → `429` with `Retry-After`.
- Moderation: an abuse rule filter (obfuscation-aware) runs first and returns `422`. If an LLM is configured it adds a second opinion (3 s timeout, fails open to the rules). Blocked messages are not stored.
- Accepted messages are broadcast to the match socket as `chat`.

## AI guardrails

- **Ask the match:** `stats.build_facts()` builds a JSON facts object from stored balls. Known intents are answered by rules. Other questions go to the LLM with only the facts JSON and strict instructions to reply `NOT_IN_DATA` when facts are missing. Any LLM answer with a number not in the facts is replaced by the refusal. No API key → unmatched questions are refused.
- **Commentary:** built from ball fields only; the LLM rewrite is validated with the same number check.
- **Innings summary:** built from innings facts, optional LLM rewrite with the same check.
- Every LLM call has a timeout and a deterministic fallback, so the live feed, chat and Ask never fail when the LLM is slow, rate-limited or missing.

## Trade-offs

| Choice | Why | Cost |
| --- | --- | --- |
| SQLite by default, PostgreSQL (Neon) when `DATABASE_URL` is set | Zero setup locally and in tests; Neon gives a managed, persistent database for the live link. One SQL dialect is translated in `db.py`, with psycopg connection pools | Two engines to keep compatible; a few SQL rules differ (quoted `"userId"` alias, `RETURNING id`, `ON CONFLICT`). SQLite still has a single writer |
| In-process hub with optional Redis pub/sub | Simple, low latency for one instance | One process holds all sockets; at very large fan-out you need a WebSocket gateway or Redis (already supported) |
| Stdlib auth (pbkdf2 + HS256) instead of a JWT library | No extra dependency | Must set `JWT_SECRET` in production; no refresh tokens or revocation list |
| Demo one match (`demo`) looping forever | Simple, always live for reviewers | `seq` grows without bound in one database file; production would archive old loops |
| Rules-first AI with optional LLM | Works offline, cheap, never blocks the feed | Wording is plainer without a key |
| Four fixtures and static rankings | No external cricket data source needed | Data is sample data; a real product would fetch live feeds |
| Server serves the built frontend | One deploy, same origin for REST and WebSocket, no CORS setup | Frontend rebuild needed on UI changes |

## What breaks first at 100,000 fans

1. **Single-process fan-out:** one `asyncio.Queue` per socket and one JSON send per client per ball. Fix: multiple instances + Redis pub/sub, pre-serialise each event once, or a dedicated WebSocket gateway.
2. **SQLite write lock and per-request connections:** all writes serialise on `BEGIN IMMEDIATE`. Fix: Postgres with `balls` partitioned by match and a read replica for replays.
3. **Reconnect stampede:** many clients asking for `since` at once. Fix: jittered backoff, capped replay per request, snapshot first.
4. **Chat rate-limit queries and LLM calls:** queue and batch them, cache moderation results, add a local queue per match.
