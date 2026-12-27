# Krikbuzz Live 🏏

A real-time cricket match centre with AI commentary, over-by-over predictions, fan chat, an AI "Ask the match" assistant, a live leaderboard and an always-live demo match (`id: demo`) that loops forever.

| Layer | Tech |
| --- | --- |
| Web client | React 19 + Vite, mobile-first, PWA (installable, offline scorecard) |
| API | Python FastAPI, stdlib SQLite storage (WAL), bearer-token auth |
| Realtime | Native WebSocket hub (`/ws`), optional Redis pub/sub for multi-instance fan-out |
| Simulator | Built-in asyncio ball simulator, one ball every 2.5 s, T20 match looping forever |
| AI | Optional LLM (Groq / OpenRouter / Gemini / OpenAI-compatible) with deterministic grounded fallbacks |

---

## Quick start

### 1. Backend (port 8000)

```bash
cd backend
pip install -r requirements.txt          # fastapi, uvicorn, httpx, pydantic
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

On first start the server creates `backend/krikbuzz_live.db`, seeds the demo match and an admin user, and starts the simulator. No API key is needed: every AI feature works offline from stored data.

### 2. Frontend (port 5173)

```bash
cd frontend
npm install
npm run dev            # http://127.0.0.1:5173 (proxies /api and /ws to port 8000)
```

Production build (optional): `npm run build` writes `frontend/dist`. When that folder exists, the backend serves it at `http://127.0.0.1:8000/` on the same origin.

### 3. Demo accounts

| Role | Email | Password |
| --- | --- | --- |
| admin | `admin@krikbuzz.live` | `Admin@12345` |
| fan | sign up in the app or `POST /api/auth/signup` | — |

Override with env vars `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `ADMIN_EMAILS` (comma-separated list promoted to admin) and `ADMIN_CODE` (if set, a signup that sends `adminCode` gets the admin role). Open signup always creates a **fan**.

---

## Environment variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | unset | PostgreSQL connection string (Neon). When set, the app stores data in PostgreSQL; when unset, it uses SQLite |
| `DB_PATH` | `backend/krikbuzz_live.db` | SQLite file (used only when `DATABASE_URL` is unset) |
| `JWT_SECRET` | dev secret | Token signing key (set in production) |
| `SIM_INTERVAL_SECONDS` | `2.5` | Time between balls (kept ≤ 3 s) |
| `SIMULATOR_ENABLED` | `1` | Set `0` on extra instances when running more than one API process |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD` / `ADMIN_NAME` / `ADMIN_EMAILS` / `ADMIN_CODE` | see above | Admin seeding and promotion |
| `REDIS_URL` | unset | Enables Redis pub/sub fan-out between instances (`pip install redis`) |
| `LLM_PROVIDER` | auto | `groq`, `openrouter`, `gemini`, or `openai` (any OpenAI-compatible endpoint) |
| `LLM_API_KEY` (or `GROQ_API_KEY` / `OPENROUTER_API_KEY` / `GEMINI_API_KEY`) | unset | Enables LLM wording. Without it, grounded rules run |
| `LLM_MODEL` | provider default | Model name |
| `LLM_BASE_URL` | provider default | For self-hosted OpenAI-compatible servers |

### Enable AI

The backend reads `backend/.env` on start. Open that file and paste your key after `LLM_API_KEY=` (no quotes). Set `LLM_PROVIDER` to `groq`, `openrouter`, `gemini` or `openai`. Then restart the backend. Default models: Groq `qwen/qwen3.8-27b`, OpenRouter `google/gemma-2-9b-it:free`, Gemini `gemini-2.0-flash`. The start log shows `LLM mode: configured` when the key works. If the key is empty or the call fails, the app falls back to the built-in rules.

---

## API contract

All request/response bodies are JSON. Authenticated routes take `Authorization: Bearer <token>`.

| Method | Path | Notes |
| --- | --- | --- |
| GET | `/api/health` | `{"status":"ok"}` |
| POST | `/api/auth/signup` | `{email,password,name}` → `{token,user}` (role `fan`) |
| POST | `/api/auth/login` | `{email,password}` → `{token,user}` |
| GET | `/api/auth/me` | Current user (auth) |
| GET | `/api/players?matchId=<id>` | Squads for all teams with roles; live match stats when the match is live |
| GET | `/api/rankings` | ICC-style ranking tables (men/women, Test/ODI/T20, batting/bowling/all-rounder/teams). Sample data for display, not official live points |
| GET | `/api/reminders` | Your match reminders (auth) |
| POST | `/api/reminders` | `{matchId}` — add a reminder for an upcoming match (auth) |
| DELETE | `/api/reminders/:matchId` | Remove your reminder (auth) |
| GET | `/api/matches` | Array of matches with live scorecard, `loop`, `nextOver`, `lastSeq`. Optional `?status=live\|upcoming\|recent` |
| GET | `/api/matches/:id` | Match detail: scorecard, `predictionContext`, squads, recent balls, summaries |
| GET | `/api/matches/:id/balls?since=<seq>` | `{"balls":[...]}` — every ball with `seq > since`, ascending |
| WS | `/ws?matchId=<id>&since=<seq>` | Replays missed balls, then live feed |
| POST | `/api/matches/:id/predictions` | `{innings,over,bucket}` (auth). `bucket` = `0-5` / `6-10` / `11+` or `0` / `1` / `2` |
| GET | `/api/matches/:id/predictions/mine` | Your picks + total points (auth) |
| GET | `/api/matches/:id/leaderboard` | Ranked array `{rank,userId,name,points,exact,close,predictions}` |
| GET | `/api/matches/:id/chat` | Last 60 chat messages |
| POST | `/api/matches/:id/chat` | `{text}` (auth). `422` if AI moderation blocks it, `429` over rate limit |
| POST | `/api/matches/:id/ask` | `{question}` → `{answer, source, grounded}` |
| POST | `/api/matches/:id/simulate` | Admin only (`403` for fans). Body optional: `{}`/`{"action":"step"}` emits one ball and returns it, `stop` / `start` pauses the auto loop |
| GET | `/api/matches/:id/summaries` | Innings summaries with 3 highlights (G2) |

### Frontend pages (hash routes)

| Route | Page |
| --- | --- |
| `#/` | Home: live match snapshot, top stories, quick links |
| `#/matches` (+ `/live`, `/recent`, `/upcoming`) | All matches with Live / Recent / Upcoming tabs and a Refresh button |
| `#/players` | Squads and player stats with Role and Team filters |
| `#/rankings` | ICC Rankings: Batting / Bowling / All Rounder / Teams, Test / ODI / T20, Men / Women |
| `#/reminders` | Match reminders for upcoming matches, with browser alerts |
| `#/match/demo` | Live match centre: scoreboard, ball feed, predictions, leaderboard, chat, Ask the match |

All pages use the dark theme with the green header. Icons and empty states work without a network connection.

### WebSocket message shapes

Every delivery is one JSON message:

```json
{
  "type": "ball",
  "seq": 42,
  "matchId": "demo",
  "loop": 0,
  "innings": 1,
  "over": 6,
  "ballInOver": 5,
  "overLabel": "6.5",
  "legal": true,
  "runs": 4,
  "batRuns": 4,
  "extras": 0,
  "extraType": null,
  "wicket": false,
  "wicketType": null,
  "batter": "Arjun Rathore",
  "bowler": "Suresh Warrier",
  "commentary": "Four at 6.5! Arjun Rathore pierces the gap off Suresh Warrier.",
  "commentarySource": "rules",
  "scorecard": { "...": "full snapshot after this ball" },
  "createdAt": "2026-12-25T10:58:27.947Z"
}
```

Other message types on the same socket: `commentary` (LLM line replaces the rule line for a `seq`), `chat`, `predictions_scored`, `innings_summary`, `match_reset` (new loop), `error`.

---

## How it works

### Data model (SQLite)

- `users` — id, email (unique), name, pbkdf2-sha256 password hash, role (`fan` | `admin`)
- `matches` — id, teams, venue, `loop` (match instance counter)
- `balls` — `(match_id, seq)` primary key, loop, innings, over (0-based), ball_in_over, legal, runs, bat_runs, extras, extra_type, wicket, wicket_type, dismissed, batter, non_striker, bowler, over_label, commentary, commentary_source, scorecard snapshot JSON, innings_ended, match_ended, created_at
- `predictions` — unique `(match_id, loop, user_id, innings, over)`, bucket (0/1/2), score, scored
- `chat_messages`, `innings_summaries`

`seq` is per match and strictly increasing by 1, across overs, innings and loops. The loop increments when the second innings ends; old balls stay in storage and the next loop starts at innings 1 with `seq` continuing.

### Live feed correctness (M2)

The simulator is the single writer for demo balls. Every delivery is stored once inside a `BEGIN IMMEDIATE` transaction, then fanned out. Overs count **legal balls only** (wides and no-balls do not advance `legalBalls`; the over label repeats the ball slot). `runs`, `wickets`, `legalBalls`, `overs` (`X.Y`) and run rate are derived from the stored rows; every ball carries a `scorecard` snapshot taken from the same in-memory state that produced it. Tests re-aggregate the stored balls and assert the snapshot matches.

### Realtime + reconnect replay (M3)

1. On connect the socket **subscribes to the match hub first**, then reads missed balls from SQLite (`seq > since`) and sends them in order.
2. Any live ball that arrives during the replay sits in the client's queue and is sent after the replay, skipping anything with `seq <= lastSent`. No gap and no duplicate is possible.
3. Clients remember their last `seq`. On disconnect the browser client reconnects with `since=lastSeq` (exponential backoff 0.5 s → 5 s) and also backfills over REST if it ever sees a gap in live messages.
4. Fan-out is an in-process `asyncio.Queue` per socket. With `REDIS_URL`, instances publish to one Redis channel and each instance delivers to its own sockets (`hub.py`), so several API instances share the feed. Run the simulator on one instance only (`SIMULATOR_ENABLED=0` elsewhere).

### Predictions (M4)

- Before an over starts, a fan picks `0-5`, `6-10` or `11+` runs for the next over (`over` is the 0-based over index; the UI shows `over + 1`).
- **Locking:** the server computes `nextOver = ceil(legalBalls / 6)` from the current innings. A prediction for an over that has started (or for another innings) gets `409`. A repeated prediction gets `409` (unique constraint).
- **Scoring:** when an over ends (6 legal balls, or the innings ends mid-over), the total runs in that over map to a bucket. Exact bucket = 10 points, adjacent bucket = 3 points, otherwise 0. Predictions are marked `scored=1` so they are never scored twice.
- **Leaderboard:** `SUM(score)` per user for the match, ordered by points, then exact picks, then earliest pick.

### Fan chat (M5)

- `POST /api/matches/:id/chat` requires a bearer token, trims and caps text at 300 characters.
- **Rate limit:** 5 messages per 10 seconds per user, checked against stored messages → `429` with `Retry-After`.
- **AI moderation:** a rule filter (obfuscation-aware abuse list + threat patterns) runs first and returns `422`. If an LLM is configured it adds a second opinion (3 s timeout, fails open to the rules). Blocked messages are never stored. Accepted messages are broadcast to the match socket.

### AI features and guardrails (M6)

- **Commentary:** every ball is broadcast immediately with a deterministic one-line commentary built only from that ball's fields (batter, bowler, over label, runs, extras, wicket). If an LLM is configured, a background task asks for one line from a JSON containing only the ball fields, validates it (≤ 18–26 words, single line, **every number must exist in the ball JSON**) and broadcasts a `commentary` update. The feed never waits for the LLM.
- **Ask the match:** `stats.build_facts()` builds a JSON facts object from the stored balls (scorecard, per-innings stats, players, top scorers, top wicket-takers, recent balls, last wicket, partnership, prediction leaders). Known intents are answered deterministically from those facts. Other questions go to the LLM with only the facts JSON and strict instructions to reply `NOT_IN_DATA` when facts are missing. Any LLM answer containing a number that is not in the facts is rejected and the refusal message is returned. With no API key, unmatched questions are refused.
- **Innings summary (G2):** when an innings ends, a summary and exactly 3 highlights are generated from the innings facts (optional LLM rewrite with the same number check), stored and broadcast.

### Bonus features

- **Wicket push notifications:** the header bell asks for notification permission; when a wicket ball arrives the browser shows a notification (click focuses the app via the service worker).
- **PWA:** web manifest + service worker cache the app shell and static assets; the last scorecard and recent balls are saved in `localStorage` and shown with an "offline" banner when the API is unreachable.
- **Voice Ask the match:** microphone button uses the Web Speech API (`en-IN`) when the browser supports it, then sends the transcript as a question.
- **Redis pub/sub scaling** (`hub.py`, optional `redis` package).

---

## Evaluation checklist coverage

Status is based on the automated tests below and on manual API checks.

| Item | Requirement | Status | Where | How it is checked |
| --- | --- | --- | --- | --- |
| M1 | Auth and roles: sign up, log in; fan and admin enforced on the server | Done | `main.py` auth routes + `get_current_user` / `require_admin`, `auth.py` | e2e: signup, login, 401, 409, fan blocked from admin route with 403; unit: password hash and token checks |
| M2 | Live feed: every ball stored with `seq`; scoreboard (runs, wickets, overs from legal balls, run rate) correct to the ball | Done | `simulator.py` (single writer, `BEGIN IMMEDIATE`), `stats.py` | e2e: re-aggregates stored balls and matches every scorecard snapshot; unit: overs/run-rate maths |
| M3 | Realtime: fan-out to every fan within 1 s; reconnect sends `since` and gets missed balls in order, then live | Done | `hub.py`, `/ws` in `main.py`, `useLiveMatch.js` | e2e: 50 WebSocket clients get the next two balls within 1 s; reconnect replay has no gap and no duplicate |
| M4 | Predictions: before each over; locked at over start; one per fan per over; 10 points exact, 3 next bucket; live leaderboard | Done | `main.py` prediction routes, `stats.py` leaderboard | e2e: lock (409), duplicate (409), scoring 10/3/0, leaderboard order; unit: bucket and scoring maths |
| M5 | Fan chat: realtime per match, 5 messages per 10 s, AI moderation blocks abuse with 422 | Done | `main.py` chat routes, `ai.py` moderation | e2e: broadcast, 422 on abuse, 429 over limit; unit: moderation rules |
| M6a | AI: one commentary line per ball, from ball data only, never blocks the feed | Done | `simulator.py`, `ai.py` commentary + number check | unit: commentary grounding and number guardrail; e2e: ball arrives before LLM update |
| M6b | AI: Ask the match from stored data, no invented numbers, refuses what data cannot answer | Done | `stats.build_facts()`, `ai.py` ask | unit + e2e: grounded answers and refusal |
| M7 | Product quality: mobile UI, loading, empty and error states, keyboard and screen-reader basics | Done | `App.css`, all pages and panels | Manual check; not covered by automated tests |
| G1 | Scale WebSocket hub with Redis pub/sub | Code included | `hub.py` `RedisBus` (needs `REDIS_URL` and `pip install redis`) | unit: two hubs with a shared fake Redis bus deliver each other's events; live run needs a Redis server |
| G2 | AI innings summary with 3 highlights at innings end | Done | `simulator.py`, `ai.py` summary | unit: 3 highlights; e2e: full 2-innings loop produces summaries |
| Bonus | Wicket push notifications | Done | `MatchPage.jsx`, `sw.js` | Manual check in a browser with notifications on |
| Bonus | PWA offline scorecard | Done | `manifest.webmanifest`, `sw.js`, `useLiveMatch.js` (`localStorage` cache + offline banner) | Manual check; service worker registers in production build only |
| Bonus | Voice Ask the match | Done | `AskPanel.jsx` (Web Speech API, `en-IN`) | Manual check in a browser that supports Web Speech API |

---

## Database: SQLite or Neon PostgreSQL

- **SQLite (default):** no setup. The file is `backend/krikbuzz_live.db`.
- **PostgreSQL (Neon):** set `DATABASE_URL` to your Neon connection string, for example
  `postgresql://USER:PASSWORD@ep-xxxx-pooler.region.aws.neon.tech/neondb?sslmode=require`.
  The app creates all tables on first start. `pip install -r requirements.txt` installs `psycopg[binary,pool]`.
  Use the **pooled** connection string from the Neon dashboard (host contains `-pooler`). The SQL in the code is shared by both engines; `backend/db.py` translates it for PostgreSQL.

Both engines pass the same 24 tests.

---

## Deployment (Render, one web service)

The backend serves the built frontend from `frontend/dist`, so one service runs the whole app on the same origin (REST + WebSocket).

1. Push this folder to a public GitHub repository (never commit `backend/.env`; use `backend/.env.example` as the list of variables).
2. On Render: **New → Web Service**, connect the repository.
   - Root directory: repository root (the folder with `backend/` and `frontend/`).
   - Build command: `pip install -r backend/requirements.txt && cd frontend && npm ci && npm run build`
   - Start command: `cd backend && python -m uvicorn main:app --host 0.0.0.0 --port $PORT`
   - Health check path: `/api/health`
3. Environment variables on Render: `JWT_SECRET` (long random string), `DATABASE_URL` (Neon connection string, pooled), `LLM_PROVIDER`, `LLM_API_KEY` (optional), `ADMIN_EMAIL`, `ADMIN_PASSWORD` (optional overrides). With Neon you do not need a Render disk. If you stay on SQLite, add a disk at `/var/data` and set `DB_PATH=/var/data/krikbuzz_live.db`.
4. Open the service URL. The demo match starts automatically and loops forever.

Notes: `frontend/dist` is in `.gitignore`, so the build runs on Render. Without `LLM_API_KEY` every AI feature still works from stored data. Set `SIM_INTERVAL_SECONDS=2.5` (default) to keep the ball rate under 3 seconds.

---

## AI usage log

| Feature | Model / provider | Input sent | Guardrail | Fallback when no key or error |
| --- | --- | --- | --- | --- |
| Ball commentary | `LLM_MODEL` (default Groq `qwen/qwen3.8-27b`; OpenRouter / Gemini / OpenAI-compatible also supported) | Only the ball fields JSON (batter, bowler, over label, runs, extras, wicket) | One line, word limit, every number must exist in the ball JSON; runs after the ball is already broadcast | Deterministic rule commentary from the same ball fields |
| Ask the match | Same LLM | The question plus the facts JSON from `stats.build_facts()` | Must reply `NOT_IN_DATA` if facts lack the answer; any number not in the facts rejects the answer | Rule answers for known intents; otherwise a refusal that says the data does not hold the answer |
| Chat moderation | Same LLM | The chat message only | Rules run first and block abuse with `422`; LLM is a second opinion, 3 s timeout, fails open to rules | Rules decide |
| Innings summary (G2) | Same LLM | Innings facts JSON | Summary plus exactly 3 highlights; same number check | Rule-built summary and highlights |

LLM calls use `httpx` with short timeouts (3–8 s) and never block the live feed, chat writes or the simulator. LLM commentary is throttled (about one rewrite every 6 s) to stay inside the Groq free-tier limit (10 requests per minute). If the provider returns `429`, the rule commentary stays.

The LLM key is read from `backend/.env` or the process environment (`LLM_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` or `GEMINI_API_KEY`). It is never sent to the browser and never committed.

---

## Tests

```bash
cd backend
python -m unittest discover -s tests -v
```

- `tests/test_unit.py` — bucket/scoring maths, overs formatting, commentary grounding, number guardrail, moderation rules, innings summary, Ask intents and refusal, and Redis pub/sub fan-out between two hubs (with a fake Redis).
- `tests/test_e2e.py` — spawns a real uvicorn process on a free port with a temp database and checks: health; signup/login/401/409; fan vs admin roles; matches and balls with `since`; scorecard re-aggregation; **50 WebSocket clients all receiving the same next two balls within 1 second**; reconnect replay in order with no gaps; prediction locking, duplicate rejection, scoring and leaderboard order; chat broadcast, `422` moderation, rate limit `429`; grounded Ask answers and refusal; and a full 2-innings match looping with innings summaries.

---

## Walkthrough notes

**How does a reconnecting fan get missed balls?** The browser keeps `lastSeq` in a ref. On close it reconnects to `/ws?matchId=demo&since=lastSeq` with backoff. The server subscribes the new socket to the hub before reading `seq > since` from SQLite, sends those balls in order while buffering live ones, then drains the buffer skipping `seq <= lastSent`. If the page was reloaded, `GET /api/matches/:id` returns `recentBalls` and `lastSeq`, and the socket starts at that `lastSeq`.

**How is the AI stopped from inventing stats?** The LLM never sees a question without the facts JSON, and never gets to put numbers into the app unchecked. Deterministic answers are primary. Any LLM answer is scanned: every number must exist in the facts object (decimals like `8.3` also allow their parts) or the answer is replaced by the refusal. Commentary is generated from ball fields only with the same number check. Moderation fails closed on rules and open on LLM errors (rules decide).

**What breaks first at 100,000 fans?**
1. **Single-process fan-out and socket count:** `hub.py` keeps one `asyncio.Queue` per socket; one instance holds thousands of sockets and every broadcast is `O(clients)` JSON sends. Fix: multiple instances + Redis pub/sub (already supported) or a dedicated WS gateway, and pre-serialise the ball JSON once per publish (it is already one `json.dumps` per socket in `ws_endpoint` — cache the serialised string per event to cut CPU).
2. **SQLite write lock and per-request connections:** all writes serialise on `BEGIN IMMEDIATE`, and every reconnect replay query scans the `(match_id, seq)` index. Fine for one match at 2.5 s per ball; many concurrent matches need Postgres, with `balls` partitioned by match and a replica for replays.
3. **Reconnect stampede after an outage:** 100k clients reconnecting at once with `since` values would replay large ranges. Fix: jittered backoff (the client already backs off; add jitter), cap replay in one request, and serve snapshots + recent balls first.
4. **Chat writes / rate-limit count query** and **LLM calls** (commentary per ball, moderation per message) are next — queue them, batch, and add a cache or local queue for moderation.

---

## Project structure

```
Krikbuzz_Live/
├── backend/
│   ├── main.py          # FastAPI routes, auth deps, WebSocket endpoint, lifespan
│   ├── simulator.py     # ball generator, innings/loop state, scoring, summaries
│   ├── stats.py         # DB-derived scorecards, leaderboard, facts for AI
│   ├── ai.py            # LLM client, commentary, moderation, Ask, summaries, guardrails
│   ├── auth.py          # pbkdf2 passwords + HS256 tokens
│   ├── hub.py           # local + Redis pub/sub fan-out
│   ├── db.py            # SQLite schema and helpers
│   ├── teams.py         # demo squads (4 teams × 11 players)
│   ├── rankings.py      # sample ICC ranking tables for /api/rankings
│   └── tests/           # unit + end-to-end contract tests
└── frontend/
    ├── src/App.jsx      # shell, hash router, nav, reminders, auth, wicket notifications
    ├── src/useLiveMatch.js  # REST bootstrap, WebSocket, reconnect, gap fill, offline cache
    ├── src/api.js       # fetch wrapper + token storage
    ├── src/format.js    # shared formatters
    ├── src/pages/       # HomePage, MatchesPage, PlayersPage, RankingsPage, RemindersPage, MatchPage
    ├── src/components/  # Scoreboard, LivePanel, PredictPanel, ChatPanel, AskPanel, LeadersPanel, AuthModal
    └── public/          # manifest.webmanifest, sw.js (PWA)
```
