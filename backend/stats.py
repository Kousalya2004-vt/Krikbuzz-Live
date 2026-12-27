"""Derived match state, scorecards, leaderboards and grounded facts."""
from __future__ import annotations

import json

from db import session
from teams import ROLE_ORDER, TEAM_A, TEAM_B, TEAM_LIST, TEAMS, VENUE

BUCKET_LABELS = ["0-5", "6-10", "11+"]


def bucket_for_runs(runs: int) -> int:
    if runs <= 5:
        return 0
    if runs <= 10:
        return 1
    return 2


def bucket_points(predicted: int, actual: int) -> int:
    if predicted == actual:
        return 10
    if abs(predicted - actual) == 1:
        return 3
    return 0


def overs_text(legal_balls: int) -> str:
    return f"{legal_balls // 6}.{legal_balls % 6}"


def round2(value: float) -> float:
    return round(float(value) + 1e-9, 2)


def get_match(match_id: str) -> dict | None:
    with session() as conn:
        row = conn.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()
    return dict(row) if row else None


def balls_since(match_id: str, since: int):
    with session() as conn:
        rows = conn.execute(
            "SELECT * FROM balls WHERE match_id=? AND seq>? ORDER BY seq ASC", (match_id, since)
        ).fetchall()
    return [dict(r) for r in rows]


# In-memory hints used only on the hot WebSocket connect path, so a burst of
# new fans does not queue behind the small database pool.
_MATCH_CACHE: set[str] = set()
_SEQ_CACHE: dict[str, int] = {}


def match_exists(match_id: str) -> bool:
    if match_id in _MATCH_CACHE:
        return True
    with session() as conn:
        row = conn.execute("SELECT 1 FROM matches WHERE id=?", (match_id,)).fetchone()
    if row is not None:
        _MATCH_CACHE.add(match_id)
    return row is not None


def note_seq(match_id: str, seq: int) -> None:
    if seq > _SEQ_CACHE.get(match_id, 0):
        _SEQ_CACHE[match_id] = seq


def last_seq(match_id: str) -> int:
    cached = _SEQ_CACHE.get(match_id)
    if cached is not None:
        return cached
    with session() as conn:
        row = conn.execute(
            "SELECT COALESCE(MAX(seq), 0) AS m FROM balls WHERE match_id=?", (match_id,)
        ).fetchone()
    value = int(row["m"] or 0)
    _SEQ_CACHE[match_id] = value
    return value


def row_to_event(row) -> dict:
    d = dict(row)
    try:
        scorecard = json.loads(d.get("scorecard") or "{}")
    except Exception:
        scorecard = {}
    return {
        "type": "ball",
        "seq": d["seq"],
        "matchId": d["match_id"],
        "loop": d["loop"],
        "innings": d["innings"],
        "over": d["over"],
        "ballInOver": d["ball_in_over"],
        "overLabel": d["over_label"],
        "legal": bool(d["legal"]),
        "runs": d["runs"],
        "batRuns": d["bat_runs"],
        "extras": d["extras"],
        "extraType": d["extra_type"],
        "wicket": bool(d["wicket"]),
        "wicketType": d["wicket_type"],
        "dismissed": d["dismissed"],
        "batter": d["batter"],
        "nonStriker": d["non_striker"],
        "bowler": d["bowler"],
        "commentary": d["commentary"],
        "commentarySource": d["commentary_source"],
        "scorecard": scorecard,
        "createdAt": d["created_at"],
    }


def initial_scorecard() -> dict:
    return {
        "innings": 1,
        "battingTeam": TEAM_A["name"],
        "bowlingTeam": TEAM_B["name"],
        "battingShort": TEAM_A["short"],
        "bowlingShort": TEAM_B["short"],
        "runs": 0,
        "wickets": 0,
        "legalBalls": 0,
        "overs": "0.0",
        "runRate": 0.0,
        "target": None,
        "runsNeeded": None,
        "ballsRemaining": 120,
        "requiredRunRate": None,
        "striker": {"name": TEAM_A["players"][0], "runs": 0, "balls": 0},
        "nonStriker": {"name": TEAM_A["players"][1], "runs": 0, "balls": 0},
        "bowler": {"name": TEAM_B["bowlers"][0], "wickets": 0, "runs": 0, "overs": "0.0"},
        "thisOver": [],
        "partnership": {"runs": 0, "balls": 0},
        "fallOfWickets": [],
        "recentOvers": [],
        "inningsEnded": False,
        "matchEnded": False,
    }


def _last_seq(match_id: str) -> int:
    with session() as conn:
        row = conn.execute("SELECT COALESCE(MAX(seq),0) AS s FROM balls WHERE match_id=?", (match_id,)).fetchone()
    return int(row["s"])


def current_snapshot(match_id: str, loop: int) -> tuple[dict, dict | None]:
    """Latest scorecard snapshot of the current loop plus the last ball row."""
    with session() as conn:
        row = conn.execute(
            "SELECT * FROM balls WHERE match_id=? AND loop=? ORDER BY seq DESC LIMIT 1", (match_id, loop)
        ).fetchone()
    if not row:
        return initial_scorecard(), None
    d = dict(row)
    try:
        snap = json.loads(d.get("scorecard") or "{}")
    except Exception:
        snap = {}
    if not snap:
        snap = initial_scorecard()
    snap["inningsEnded"] = False
    snap["matchEnded"] = False
    return snap, d


def prediction_context(match: dict) -> dict:
    snap, _ = current_snapshot(match["id"], match["loop"])
    legal = int(snap.get("legalBalls", 0))
    next_over = legal // 6 + (1 if legal % 6 else 0)
    return {
        "loop": match["loop"],
        "innings": int(snap.get("innings", 1)),
        "nextOver": min(next_over, 19),
        "currentOver": min(legal // 6, 19),
        "inProgress": legal % 6 != 0,
        "legalBalls": legal,
    }


def match_payload(match: dict, detail: bool = False) -> dict:
    mid = match["id"]
    snap, _ = current_snapshot(mid, match["loop"])
    ctx = prediction_context(match)
    last_seq = _last_seq(mid)
    payload = {
        "id": mid,
        "name": match["name"],
        "status": match["status"],
        "venue": match["venue"],
        "loop": match["loop"],
        "innings": ctx["innings"],
        "nextOver": ctx["nextOver"],
        "overInProgress": ctx["inProgress"],
        "lastSeq": last_seq,
        "startTime": match.get("start_time"),
        "result": match.get("result"),
        "matchType": match.get("match_type") or "T20",
        "series": match.get("series") or "",
        "teamAScore": match.get("team_a_score"),
        "teamBScore": match.get("team_b_score"),
        "teams": {
            "a": {"name": match["team_a"], "short": match["team_a_short"]},
            "b": {"name": match["team_b"], "short": match["team_b_short"]},
        },
        "scorecard": snap,
        "predictionContext": ctx,
    }
    if detail:
        rows = balls_since(mid, 0)
        loop_rows = [r for r in rows if r["loop"] == match["loop"]]
        payload["recentBalls"] = [row_to_event(r) for r in loop_rows[-40:]]
        payload["squads"] = {TEAM_A["name"]: TEAM_A["players"], TEAM_B["name"]: TEAM_B["players"]}
        with session() as conn:
            summaries = conn.execute(
                "SELECT * FROM innings_summaries WHERE match_id=? AND loop=? ORDER BY innings",
                (mid, match["loop"]),
            ).fetchall()
        payload["summaries"] = [
            {
                "innings": s["innings"],
                "text": s["text"],
                "highlights": json.loads(s["highlights"] or "[]"),
                "source": s["source"],
                "updatedAt": s["updated_at"],
            }
            for s in summaries
        ]
    return payload


def add_upcoming_extras(items: list[dict]) -> list[dict]:
    """Add a probable XI and a preview built from stored facts to upcoming matches."""
    completed = [m for m in items if m.get("status") == "completed"]
    for m in items:
        if m.get("status") != "upcoming":
            continue
        a = m["teams"]["a"]["name"]
        b = m["teams"]["b"]["name"]
        xi = []
        for name in (a, b):
            team = TEAMS.get(name)
            if team:
                xi.append({"team": name, "short": team["short"], "players": team["players"][:11]})
        m["probableXI"] = xi
        wins = {a: 0, b: 0}
        played = 0
        for c in completed:
            ca, cb = c["teams"]["a"]["name"], c["teams"]["b"]["name"]
            if {ca, cb} != {a, b}:
                continue
            played += 1
            result = c.get("result") or ""
            if result.startswith(a):
                wins[a] += 1
            elif result.startswith(b):
                wins[b] += 1
        series = m.get("series") or "this series"
        text = f"{a} play {b} in the {series} at {m['venue']}. It is a {m.get('matchType') or 'T20'} match."
        if played:
            s_played = "result" if played == 1 else "results"
            s_a = "win" if wins[a] == 1 else "wins"
            s_b = "win" if wins[b] == 1 else "wins"
            text += f" In {played} stored {s_played} between these teams, {a} have {wins[a]} {s_a} and {b} have {wins[b]} {s_b}."
        else:
            text += " No stored results between these teams yet."
        m["preview"] = text
    return items


def player_bio(name: str, team: str, role: str) -> str:
    if role == "Wicketkeeper":
        return f"Wicketkeeper for {team}. Busy middle-order batter who keeps the innings together."
    if role == "Batter":
        return f"Top-order batter for {team}. Looks for boundaries and scores at a quick rate."
    if role == "All-rounder":
        return f"All-rounder for {team}. Contributes with both bat and ball."
    return f"Strike bowler for {team}. Bowls tight lines in the powerplay and at the death."


def players_payload(match: dict | None = None) -> dict:
    """All squads with roles and live match stats when the match is live."""
    live: dict = {}
    if match and match.get("status") == "live":
        try:
            live = build_facts(match)["players"]
        except Exception:
            live = {}
    teams_out = []
    for team in TEAM_LIST:
        rows = []
        for name in team["players"]:
            role = team.get("roles", {}).get(name, "Batter")
            st = live.get(name) or {}
            rows.append(
                {
                    "name": name,
                    "team": team["name"],
                    "teamShort": team["short"],
                    "role": role,
                    "bio": player_bio(name, team["name"], role),
                    "runs": st.get("runs", 0),
                    "balls": st.get("balls", 0),
                    "strikeRate": st.get("strikeRate", 0.0),
                    "fours": st.get("fours", 0),
                    "sixes": st.get("sixes", 0),
                    "out": bool(st.get("out", False)),
                    "batted": bool(st.get("batted", False)),
                    "bowled": bool(st.get("bowled", False)),
                    "wickets": st.get("wickets", 0),
                    "bowlRuns": st.get("bowlRuns", 0),
                    "bowlOvers": st.get("bowlOvers", "0.0"),
                    "economy": st.get("economy", 0.0),
                }
            )
        teams_out.append({"name": team["name"], "short": team["short"], "players": rows})
    return {"teams": teams_out, "roles": ROLE_ORDER, "matchId": match["id"] if match else None}


def leaderboard(match_id: str) -> list[dict]:
    with session() as conn:
        rows = conn.execute(
            """
            SELECT p.user_id AS "userId", u.name AS name,
                   SUM(p.score) AS points,
                   SUM(CASE WHEN p.score = 10 THEN 1 ELSE 0 END) AS exact,
                   SUM(CASE WHEN p.score = 3 THEN 1 ELSE 0 END) AS close,
                   SUM(CASE WHEN p.scored = 1 THEN 1 ELSE 0 END) AS settled,
                   COUNT(*) AS predictions,
                   MIN(p.created_at) AS firstPick
            FROM predictions p JOIN users u ON u.id = p.user_id
            WHERE p.match_id = ?
            GROUP BY p.user_id, u.name
            ORDER BY points DESC, exact DESC, firstPick ASC
            """,
            (match_id,),
        ).fetchall()
    out = []
    for i, r in enumerate(rows, start=1):
        d = dict(r)
        d.pop("firstPick", None)
        d["rank"] = i
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# Facts built from stored balls — the only source for "Ask the match"
# ---------------------------------------------------------------------------

def _empty_team_stats() -> dict:
    return {"runs": 0, "balls": 0, "fours": 0, "sixes": 0, "out": False}


def _short_ball_summary(b: dict) -> str:
    if b["wicket"]:
        return f"Wicket: {b['dismissed']} ({b['wicket_type']}) off {b['bowler']}"
    if b["extra_type"] == "wide":
        return f"Wide by {b['bowler']} ({b['runs']} run)"
    if b["extra_type"] == "noball":
        return f"No ball by {b['bowler']} ({b['runs']} run)"
    if b["extra_type"] in ("bye", "legbye"):
        return f"{b['extras']} {b['extra_type']}s off {b['bowler']}"
    return f"{b['runs']} run{'s' if b['runs'] != 1 else ''} by {b['batter']} off {b['bowler']}"


def build_facts(match: dict) -> dict:
    mid = match["id"]
    loop = match["loop"]
    rows = [r for r in balls_since(mid, 0) if r["loop"] == loop]
    snap, _ = current_snapshot(mid, loop)
    ctx = prediction_context(match)

    innings_rows: dict[int, list[dict]] = {}
    for r in rows:
        innings_rows.setdefault(r["innings"], []).append(r)

    players: dict[str, dict] = {}

    def player(name: str, team: str) -> dict:
        if name not in players:
            players[name] = {
                "name": name,
                "team": team,
                "runs": 0,
                "balls": 0,
                "fours": 0,
                "sixes": 0,
                "strikeRate": 0.0,
                "out": False,
                "wickets": 0,
                "bowlRuns": 0,
                "bowlBalls": 0,
                "bowlOvers": "0.0",
                "economy": 0.0,
                "batted": False,
                "bowled": False,
            }
        return players[name]

    for teams in (TEAM_A, TEAM_B):
        for name in teams["players"]:
            player(name, teams["name"])

    innings_list = []
    last_wicket = None
    running = {1: [0, 0], 2: [0, 0]}  # innings -> [runs, wickets]
    for r in rows:
        running[r["innings"]][0] += r["runs"]
        if r["wicket"]:
            running[r["innings"]][1] += 1

    for inn_no in sorted(innings_rows):
        inn_rows = innings_rows[inn_no]
        batting = TEAM_A if inn_no == 1 else TEAM_B
        bowling = TEAM_B if inn_no == 1 else TEAM_A
        runs = sum(r["runs"] for r in inn_rows)
        wickets = sum(r["wicket"] for r in inn_rows)
        legal = sum(r["legal"] for r in inn_rows)
        fours = sum(1 for r in inn_rows if r["bat_runs"] == 4)
        sixes = sum(1 for r in inn_rows if r["bat_runs"] == 6)
        extras = sum(r["extras"] for r in inn_rows)
        rr = round2(runs / (legal / 6)) if legal else 0.0

        batters: dict[str, dict] = {}
        bowlers: dict[str, dict] = {}
        fow = []
        score = 0
        wk = 0
        for r in inn_rows:
            score += r["runs"]
            if r["wicket"]:
                wk += 1
            bat = batters.setdefault(r["batter"], _empty_team_stats())
            if r["legal"]:
                bat["balls"] += 1
            if r["bat_runs"] and r["extra_type"] is None:
                bat["runs"] += r["bat_runs"]
            if r["bat_runs"] == 4 and r["extra_type"] is None:
                bat["fours"] += 1
            if r["bat_runs"] == 6 and r["extra_type"] is None:
                bat["sixes"] += 1
            if r["dismissed"]:
                batters.setdefault(r["dismissed"], _empty_team_stats())["out"] = True
            # ensure non-striker registered as participant
            batters.setdefault(r["non_striker"], _empty_team_stats())
            bw = bowlers.setdefault(r["bowler"], {"runs": 0, "balls": 0, "wickets": 0})
            conceded = r["runs"] - (r["extras"] if r["extra_type"] in ("legbye", "bye") else 0)
            bw["runs"] += conceded
            if r["legal"]:
                bw["balls"] += 1
            if r["wicket"] and r["wicket_type"] != "run out":
                bw["wickets"] += 1
            if r["wicket"]:
                fow.append({
                    "score": score,
                    "wicket": wk,
                    "batter": r["dismissed"],
                    "overLabel": r["over_label"],
                    "wicketType": r["wicket_type"],
                })
                last_wicket = {
                    "batter": r["dismissed"],
                    "wicketType": r["wicket_type"],
                    "bowler": r["bowler"],
                    "overLabel": r["over_label"],
                    "team": batting["name"],
                    "score": score,
                    "wicket": wk,
                    "seq": r["seq"],
                }

        top_batters = []
        for name, st in batters.items():
            if st["balls"] == 0 and st["runs"] == 0 and not st["out"]:
                continue
            p = player(name, batting["name"])
            p["batted"] = True
            p["runs"] += st["runs"]
            p["balls"] += st["balls"]
            p["fours"] += st["fours"]
            p["sixes"] += st["sixes"]
            p["out"] = p["out"] or st["out"]
            sr = round2(st["runs"] / st["balls"] * 100) if st["balls"] else 0.0
            top_batters.append({
                "name": name,
                "team": batting["name"],
                "runs": st["runs"],
                "balls": st["balls"],
                "fours": st["fours"],
                "sixes": st["sixes"],
                "strikeRate": sr,
                "out": st["out"],
            })
        top_batters.sort(key=lambda x: (-x["runs"], x["balls"], x["name"]))

        top_bowlers = []
        for name, st in bowlers.items():
            p = player(name, bowling["name"])
            p["bowled"] = True
            p["wickets"] += st["wickets"]
            p["bowlRuns"] += st["runs"]
            p["bowlBalls"] += st["balls"]
            econ = round2(st["runs"] / (st["balls"] / 6)) if st["balls"] else 0.0
            top_bowlers.append({
                "name": name,
                "team": bowling["name"],
                "wickets": st["wickets"],
                "runs": st["runs"],
                "balls": st["balls"],
                "overs": overs_text(st["balls"]),
                "economy": econ,
            })
        top_bowlers.sort(key=lambda x: (-x["wickets"], x["runs"], x["name"]))

        innings_list.append({
            "innings": inn_no,
            "team": batting["name"],
            "opponent": bowling["name"],
            "runs": runs,
            "wickets": wickets,
            "legalBalls": legal,
            "overs": overs_text(legal),
            "runRate": rr,
            "fours": fours,
            "sixes": sixes,
            "extras": extras,
            "topBatters": top_batters,
            "topBowlers": top_bowlers,
            "fallOfWickets": fow,
        })

    for p in players.values():
        p["strikeRate"] = round2(p["runs"] / p["balls"] * 100) if p["balls"] else 0.0
        p["bowlOvers"] = overs_text(p["bowlBalls"])
        p["economy"] = round2(p["bowlRuns"] / (p["bowlBalls"] / 6)) if p["bowlBalls"] else 0.0
        p.pop("bowlBalls", None)

    top_scorers = sorted(
        [p for p in players.values() if p["batted"]],
        key=lambda p: (-p["runs"], p["balls"], p["name"]),
    )
    top_wicket_takers = sorted(
        [p for p in players.values() if p["bowled"]],
        key=lambda p: (-p["wickets"], p["bowlRuns"], p["name"]),
    )

    recent = []
    for r in rows[-10:]:
        recent.append({
            "seq": r["seq"],
            "innings": r["innings"],
            "overLabel": r["over_label"],
            "batter": r["batter"],
            "bowler": r["bowler"],
            "runs": r["runs"],
            "wicket": bool(r["wicket"]),
            "wicketType": r["wicket_type"],
            "extraType": r["extra_type"],
            "commentary": r["commentary"],
            "summary": _short_ball_summary(r),
        })

    with session() as conn:
        summ = conn.execute(
            "SELECT * FROM innings_summaries WHERE match_id=? AND loop=? ORDER BY innings DESC LIMIT 1",
            (mid, loop),
        ).fetchone()
    last_summary = None
    if summ:
        last_summary = {
            "innings": summ["innings"],
            "text": summ["text"],
            "highlights": json.loads(summ["highlights"] or "[]"),
            "source": summ["source"],
        }

    score = {
        "innings": int(snap.get("innings", 1)),
        "battingTeam": snap.get("battingTeam"),
        "bowlingTeam": snap.get("bowlingTeam"),
        "battingShort": snap.get("battingShort"),
        "bowlingShort": snap.get("bowlingShort"),
        "runs": snap.get("runs", 0),
        "wickets": snap.get("wickets", 0),
        "legalBalls": snap.get("legalBalls", 0),
        "overs": snap.get("overs", "0.0"),
        "runRate": snap.get("runRate", 0.0),
        "target": snap.get("target"),
        "runsNeeded": snap.get("runsNeeded"),
        "ballsRemaining": snap.get("ballsRemaining", 120),
        "requiredRunRate": snap.get("requiredRunRate"),
        "striker": snap.get("striker"),
        "nonStriker": snap.get("nonStriker"),
        "bowler": snap.get("bowler"),
        "partnership": snap.get("partnership") or {"runs": 0, "balls": 0},
        "thisOver": snap.get("thisOver", []),
    }

    return {
        "match": {
            "id": mid,
            "name": match["name"],
            "venue": match["venue"] or VENUE,
            "status": match["status"],
            "loop": loop,
            "innings": ctx["innings"],
            "nextOver": ctx["nextOver"],
            "lastSeq": _last_seq(mid),
        },
        "teams": {
            "a": match["team_a"],
            "b": match["team_b"],
            "batting": snap.get("battingTeam"),
            "bowling": snap.get("bowlingTeam"),
        },
        "squads": {TEAM_A["name"]: TEAM_A["players"], TEAM_B["name"]: TEAM_B["players"]},
        "score": score,
        "innings": innings_list,
        "players": players,
        "topScorers": top_scorers,
        "topWicketTakers": top_wicket_takers,
        "recentBalls": recent,
        "lastWicket": last_wicket,
        "predictions": leaderboard(mid)[:5],
        "lastInningsSummary": last_summary,
    }


def innings_facts(match_id: str, loop: int, innings_no: int) -> dict | None:
    """Compact facts for one innings, used by the innings summary."""
    with session() as conn:
        match_row = conn.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()
    if not match_row:
        return None
    match = dict(match_row)
    loop = match["loop"] if loop is None else loop

    rows = [r for r in balls_since(match_id, 0) if r["loop"] == loop and r["innings"] == innings_no]
    if not rows:
        return None
    batting = TEAM_A if innings_no == 1 else TEAM_B
    bowling = TEAM_B if innings_no == 1 else TEAM_A
    runs = sum(r["runs"] for r in rows)
    wickets = sum(r["wicket"] for r in rows)
    legal = sum(r["legal"] for r in rows)
    fours = sum(1 for r in rows if r["bat_runs"] == 4)
    sixes = sum(1 for r in rows if r["bat_runs"] == 6)
    extras = sum(r["extras"] for r in rows)
    rr = round2(runs / (legal / 6)) if legal else 0.0

    bat: dict[str, dict] = {}
    bowl: dict[str, dict] = {}
    for r in rows:
        b = bat.setdefault(r["batter"], {"name": r["batter"], "runs": 0, "balls": 0, "fours": 0, "sixes": 0})
        if r["legal"]:
            b["balls"] += 1
        if r["extra_type"] is None:
            b["runs"] += r["bat_runs"]
            if r["bat_runs"] == 4:
                b["fours"] += 1
            if r["bat_runs"] == 6:
                b["sixes"] += 1
        bw = bowl.setdefault(r["bowler"], {"name": r["bowler"], "wickets": 0, "runs": 0, "balls": 0})
        conceded = r["runs"] - (r["extras"] if r["extra_type"] in ("legbye", "bye") else 0)
        bw["runs"] += conceded
        if r["legal"]:
            bw["balls"] += 1
        if r["wicket"] and r["wicket_type"] != "run out":
            bw["wickets"] += 1

    top_batter = max(bat.values(), key=lambda x: (x["runs"], -x["balls"])) if bat else None
    top_bowler = min(bowl.values(), key=lambda x: (-x["wickets"], x["runs"])) if bowl else None
    if top_bowler is not None:
        top_bowler = dict(top_bowler)
        top_bowler["overs"] = overs_text(top_bowler["balls"])
        top_bowler.pop("balls", None)
    return {
        "innings": innings_no,
        "team": batting["name"],
        "opponent": bowling["name"],
        "runs": runs,
        "wickets": wickets,
        "legalBalls": legal,
        "overs": overs_text(legal),
        "runRate": rr,
        "fours": fours,
        "sixes": sixes,
        "extras": extras,
        "topBatter": top_batter,
        "topBowler": top_bowler,
    }
