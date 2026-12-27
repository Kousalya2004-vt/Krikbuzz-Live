"""Krikbuzz Live API — FastAPI app with REST, WebSocket hub and ball simulator."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional


def _load_dotenv(path: str = ".env") -> None:
    """Load KEY=VALUE lines from backend/.env into the process environment."""
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), path)
    try:
        with open(env_path, encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if not key or not value or key in os.environ:
                    continue
                if value.upper().startswith(("YOUR_", "PASTE")):
                    continue
                os.environ[key] = value
    except OSError:
        pass


_load_dotenv()

from fastapi import Depends, FastAPI, Header, HTTPException, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import ai
import auth
import rankings
import stats
from db import IntegrityError, init_db, session, transaction, utcnow
from hub import Hub
from simulator import Simulator
from teams import TEAM_A, TEAM_B, TEAM_C, TEAM_D, VENUE

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("krikbuzz")

DEMO_ID = "demo"
SIM_INTERVAL = float(os.environ.get("SIM_INTERVAL_SECONDS", "2.5"))
CHAT_RATE_LIMIT = 5
CHAT_RATE_WINDOW_SECONDS = 10
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

hub = Hub()
simulator: Simulator | None = None
sim_task: asyncio.Task | None = None


# ---------------------------------------------------------------------------
# Seed + lifespan
# ---------------------------------------------------------------------------

def _bump_demo_loop() -> int:
    now = utcnow()
    with transaction() as conn:
        admin_email = os.environ.get("ADMIN_EMAIL", "admin@krikbuzz.live").strip().lower()
        admin_password = os.environ.get("ADMIN_PASSWORD", "Admin@12345")
        admin_name = os.environ.get("ADMIN_NAME", "Krikbuzz Admin")
        existing = conn.execute("SELECT id FROM users WHERE email=?", (admin_email,)).fetchone()
        if not existing:
            conn.execute(
                "INSERT INTO users (id, email, name, password_hash, role, created_at) VALUES (?,?,?,?,?,?)",
                (auth.new_id(), admin_email, admin_name, auth.hash_password(admin_password), "admin", now),
            )
        for email in [e.strip().lower() for e in os.environ.get("ADMIN_EMAILS", "").split(",") if e.strip()]:
            conn.execute("UPDATE users SET role='admin' WHERE email=?", (email,))

        row = conn.execute("SELECT * FROM matches WHERE id=?", (DEMO_ID,)).fetchone()
        if not row:
            conn.execute(
                """INSERT INTO matches (id, name, status, venue, team_a, team_b, team_a_short, team_b_short,
                                        loop, created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    DEMO_ID,
                    f"{TEAM_A['name']} vs {TEAM_B['name']}",
                    "live",
                    VENUE,
                    TEAM_A["name"],
                    TEAM_B["name"],
                    TEAM_A["short"],
                    TEAM_B["short"],
                    0,
                    now,
                    now,
                ),
            )
            return 0
        # New server run = new loop; sequence numbers keep increasing.
        new_loop = int(row["loop"]) + 1
        conn.execute("UPDATE matches SET loop=?, updated_at=? WHERE id=?", (new_loop, now, DEMO_ID))
        return new_loop


# Upcoming and completed fixtures. Times are minutes from server start.
FIXTURES = [
    {
        "id": "up-1",
        "status": "upcoming",
        "team_a": TEAM_C,
        "team_b": TEAM_D,
        "venue": "Arun Jaitley Stadium, Delhi",
        "series": "National T20 Cup 2026-27",
        "match_type": "1st T20I",
        "offset": 120,
    },
    {
        "id": "up-2",
        "status": "upcoming",
        "team_a": TEAM_A,
        "team_b": TEAM_C,
        "venue": "Wankhede Stadium, Mumbai",
        "series": "National T20 Cup 2026-27",
        "match_type": "2nd T20I",
        "offset": 27 * 60,
    },
    {
        "id": "up-3",
        "status": "upcoming",
        "team_a": TEAM_B,
        "team_b": TEAM_D,
        "venue": "M. A. Chidambaram Stadium, Chennai",
        "series": "South Zone Trophy 2026-27",
        "match_type": "Final",
        "offset": 2 * 24 * 60 + 5 * 60,
    },
    {
        "id": "done-1",
        "status": "completed",
        "team_a": TEAM_A,
        "team_b": TEAM_B,
        "venue": "Wankhede Stadium, Mumbai",
        "series": "National T20 Cup 2026-27",
        "match_type": "3rd T20I",
        "offset": -6 * 60,
        "team_a_score": "191/8 (20)",
        "team_b_score": "161/7 (20)",
        "result": "Mumbai Mavericks won by 30 runs",
    },
    {
        "id": "done-2",
        "status": "completed",
        "team_a": TEAM_D,
        "team_b": TEAM_C,
        "venue": "Eden Gardens, Kolkata",
        "series": "South Zone Trophy 2026-27",
        "match_type": "2nd T20I",
        "offset": -24 * 60,
        "team_a_score": "168/8 (20)",
        "team_b_score": "169/5 (16.3)",
        "result": "Delhi Dynamos won by 5 wickets",
    },
    {
        "id": "done-3",
        "status": "completed",
        "team_a": TEAM_B,
        "team_b": TEAM_C,
        "venue": "M. A. Chidambaram Stadium, Chennai",
        "series": "South Zone Trophy 2026-27",
        "match_type": "1st T20I",
        "offset": -48 * 60,
        "team_a_score": "145/9 (20)",
        "team_b_score": "146/6 (18.2)",
        "result": "Delhi Dynamos won by 4 wickets",
    },
]


def _seed_fixtures() -> None:
    """Add the upcoming and completed matches. Times move with the server start."""
    now_dt = datetime.now(timezone.utc)
    now = utcnow()
    with transaction() as conn:
        for fx in FIXTURES:
            a, b = fx["team_a"], fx["team_b"]
            start = (now_dt + timedelta(minutes=fx["offset"])).isoformat(timespec="seconds").replace("+00:00", "Z")
            conn.execute(
                """INSERT INTO matches (id, name, status, venue, team_a, team_b, team_a_short, team_b_short,
                                        loop, start_time, result, match_type, series, team_a_score, team_b_score,
                                        created_at, updated_at)
                   VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET
                        status=excluded.status, venue=excluded.venue,
                        team_a=excluded.team_a, team_b=excluded.team_b,
                        team_a_short=excluded.team_a_short, team_b_short=excluded.team_b_short,
                        start_time=excluded.start_time, result=excluded.result,
                        match_type=excluded.match_type, series=excluded.series,
                        team_a_score=excluded.team_a_score, team_b_score=excluded.team_b_score,
                        updated_at=excluded.updated_at""",
                (
                    fx["id"], f"{a['name']} vs {b['name']}", fx["status"], fx["venue"],
                    a["name"], b["name"], a["short"], b["short"],
                    start, fx.get("result"), fx["match_type"], fx["series"],
                    fx.get("team_a_score"), fx.get("team_b_score"), now, now,
                ),
            )


@asynccontextmanager
async def lifespan(app: FastAPI):
    global simulator, sim_task
    init_db()
    _bump_demo_loop()
    _seed_fixtures()
    await hub.start()
    simulator = Simulator(hub, DEMO_ID)
    simulator.reset_loop()
    if os.environ.get("SIMULATOR_ENABLED", "1").strip() not in ("0", "false", "False"):
        sim_task = asyncio.create_task(simulator.run(SIM_INTERVAL))
        log.info("Simulator started: %s every %.2fs", DEMO_ID, SIM_INTERVAL)
    else:
        log.info("Simulator disabled by env (SIMULATOR_ENABLED=0)")
    log.info("LLM mode: %s", "configured" if ai.llm_enabled() else "offline grounded fallback")
    try:
        yield
    finally:
        if sim_task is not None:
            sim_task.cancel()
            try:
                await sim_task
            except Exception:
                pass
        await hub.stop()


app = FastAPI(title="Krikbuzz Live API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Auth helpers
# ---------------------------------------------------------------------------

def _public_user(row) -> dict:
    return {"id": row["id"], "email": row["email"], "name": row["name"], "role": row["role"]}


def get_current_user(authorization: Optional[str] = Header(None)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token", headers={"WWW-Authenticate": "Bearer"})
    payload = auth.decode_token(authorization.split(" ", 1)[1].strip())
    if not payload:
        raise HTTPException(401, "Invalid or expired token", headers={"WWW-Authenticate": "Bearer"})
    with session() as conn:
        row = conn.execute("SELECT id, email, name, role FROM users WHERE id=?", (payload["sub"],)).fetchone()
    if not row:
        raise HTTPException(401, "User not found")
    return _public_user(row)


def require_admin(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(403, "Admin role required")
    return user


def _match_or_404(match_id: str) -> dict:
    match = stats.get_match(match_id)
    if not match:
        raise HTTPException(404, "Match not found")
    return match


# ---------------------------------------------------------------------------
# Request bodies
# ---------------------------------------------------------------------------

class SignupBody(BaseModel):
    email: str
    password: str
    name: str
    adminCode: Optional[str] = None


class LoginBody(BaseModel):
    email: str
    password: str


class PredictionBody(BaseModel):
    innings: int
    over: int
    bucket: int | str


class ChatBody(BaseModel):
    text: str


class AskBody(BaseModel):
    question: str


class SimulateBody(BaseModel):
    action: str = "step"


class ReminderBody(BaseModel):
    matchId: str


# ---------------------------------------------------------------------------
# Health + auth
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/auth/signup")
def signup(body: SignupBody):
    email = body.email.strip().lower()
    name = body.name.strip()
    if not EMAIL_RE.match(email):
        raise HTTPException(400, "Enter a valid email address")
    if len(body.password) < 6:
        raise HTTPException(400, "Password must be at least 6 characters")
    if not name:
        raise HTTPException(400, "Name is required")
    if len(name) > 60:
        name = name[:60]
    admin_code = os.environ.get("ADMIN_CODE", "").strip()
    role = "admin" if admin_code and body.adminCode == admin_code else "fan"
    user = {
        "id": auth.new_id(),
        "email": email,
        "name": name,
        "role": role,
        "created_at": utcnow(),
    }
    try:
        with transaction() as conn:
            conn.execute(
                "INSERT INTO users (id, email, name, password_hash, role, created_at) VALUES (?,?,?,?,?,?)",
                (user["id"], email, name, auth.hash_password(body.password), role, user["created_at"]),
            )
    except IntegrityError:
        raise HTTPException(409, "An account with this email already exists")
    public = {"id": user["id"], "email": email, "name": name, "role": role}
    return {"token": auth.create_token(public), "user": public}


@app.post("/api/auth/login")
def login(body: LoginBody):
    email = body.email.strip().lower()
    with session() as conn:
        row = conn.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not row or not auth.verify_password(body.password, row["password_hash"]):
        raise HTTPException(401, "Invalid email or password")
    public = _public_user(row)
    return {"token": auth.create_token(public), "user": public}


@app.get("/api/auth/me")
def me(user: dict = Depends(get_current_user)):
    return {"user": user}


# ---------------------------------------------------------------------------
# Matches + live feed
# ---------------------------------------------------------------------------

@app.get("/api/matches")
def list_matches(status: Optional[str] = None):
    with session() as conn:
        rows = conn.execute("SELECT * FROM matches").fetchall()
    items = [stats.match_payload(dict(r)) for r in rows]
    if status:
        want = {"live": "live", "upcoming": "upcoming", "recent": "completed", "completed": "completed"}.get(status.strip().lower())
        if not want:
            raise HTTPException(400, "status must be live, upcoming or recent")
        items = [m for m in items if m["status"] == want]

    live = [m for m in items if m["status"] == "live"]
    upcoming = sorted([m for m in items if m["status"] == "upcoming"], key=lambda m: m.get("startTime") or "")
    completed = sorted([m for m in items if m["status"] == "completed"], key=lambda m: m.get("startTime") or "", reverse=True)
    return stats.add_upcoming_extras(live + upcoming + completed)


@app.get("/api/players")
def get_players(matchId: Optional[str] = None):
    match = stats.get_match(matchId) if matchId else stats.get_match(DEMO_ID)
    return stats.players_payload(match)


@app.get("/api/rankings")
def get_rankings():
    return rankings.rankings_payload()


# ---------------------------------------------------------------------------
# Reminders for upcoming matches
# ---------------------------------------------------------------------------

@app.get("/api/reminders")
def get_reminders(user: dict = Depends(get_current_user)):
    with session() as conn:
        rows = conn.execute(
            """SELECT r.match_id AS reminder_match_id, r.created_at AS reminder_created_at, m.*
               FROM reminders r JOIN matches m ON m.id = r.match_id
               WHERE r.user_id = ?
               ORDER BY m.start_time ASC""",
            (user["id"],),
        ).fetchall()
    out = []
    for row in rows:
        d = dict(row)
        mid = d.pop("reminder_match_id")
        created = d.pop("reminder_created_at")
        out.append({"matchId": mid, "createdAt": created, "match": stats.match_payload(d)})
    return {"reminders": out}


@app.post("/api/reminders")
def add_reminder(body: ReminderBody, user: dict = Depends(get_current_user)):
    match = _match_or_404(body.matchId)
    if match["status"] != "upcoming":
        raise HTTPException(400, "Reminders are only for upcoming matches")
    with transaction() as conn:
        conn.execute(
            "INSERT OR IGNORE INTO reminders (user_id, match_id, created_at) VALUES (?,?,?)",
            (user["id"], match["id"], utcnow()),
        )
    return {"matchId": match["id"], "reminder": True}


@app.delete("/api/reminders/{match_id}")
def delete_reminder(match_id: str, user: dict = Depends(get_current_user)):
    with transaction() as conn:
        conn.execute("DELETE FROM reminders WHERE user_id=? AND match_id=?", (user["id"], match_id))
    return {"matchId": match_id, "reminder": False}


@app.get("/api/matches/{match_id}")
def get_match(match_id: str):
    match = _match_or_404(match_id)
    return stats.match_payload(match, detail=True)


@app.get("/api/matches/{match_id}/balls")
def get_balls(match_id: str, since: int = 0):
    _match_or_404(match_id)
    rows = stats.balls_since(match_id, max(0, since))
    return {"balls": [stats.row_to_event(r) for r in rows]}


@app.get("/api/matches/{match_id}/summaries")
def get_summaries(match_id: str):
    match = _match_or_404(match_id)
    with session() as conn:
        rows = conn.execute(
            "SELECT * FROM innings_summaries WHERE match_id=? AND loop=? ORDER BY innings",
            (match_id, match["loop"]),
        ).fetchall()
    return {
        "summaries": [
            {
                "innings": r["innings"],
                "text": r["text"],
                "highlights": json.loads(r["highlights"] or "[]"),
                "source": r["source"],
                "updatedAt": r["updated_at"],
            }
            for r in rows
        ]
    }


# ---------------------------------------------------------------------------
# Predictions + leaderboard
# ---------------------------------------------------------------------------

def _normalize_bucket(bucket: int | str) -> int:
    if isinstance(bucket, bool):
        raise ValueError
    if isinstance(bucket, int):
        if bucket in (0, 1, 2):
            return bucket
        raise ValueError
    raw = str(bucket).strip().lower().replace("–", "-").replace("—", "-").replace(" ", "")
    if raw in ("0", "1", "2"):
        return int(raw)
    mapping = {
        "0-5": 0, "0to5": 0, "0-5runs": 0,
        "6-10": 1, "6to10": 1, "6-10runs": 1,
        "11+": 2, "11plus": 2, "11+": 2, "11ormore": 2,
    }
    if raw in mapping:
        return mapping[raw]
    raise ValueError


@app.post("/api/matches/{match_id}/predictions")
def create_prediction(match_id: str, body: PredictionBody, user: dict = Depends(get_current_user)):
    match = _match_or_404(match_id)
    try:
        bucket = _normalize_bucket(body.bucket)
    except ValueError:
        raise HTTPException(400, "bucket must be 0-5, 6-10 or 11+ (or 0, 1, 2)")
    if body.innings not in (1, 2):
        raise HTTPException(400, "innings must be 1 or 2")
    if body.over < 0 or body.over > 19:
        raise HTTPException(400, "over must be between 0 and 19")
    ctx = stats.prediction_context(match)
    if body.innings != ctx["innings"]:
        raise HTTPException(409, f"Predictions are locked: only innings {ctx['innings']} is open")
    if body.over < ctx["nextOver"]:
        raise HTTPException(409, f"Predictions are locked: over {body.over} has already started")
    now = utcnow()
    try:
        with transaction() as conn:
            cur = conn.execute(
                """INSERT INTO predictions (match_id, loop, user_id, innings, over, bucket, bucket_label, created_at)
                   VALUES (?,?,?,?,?,?,?,?) RETURNING id""",
                (match_id, match["loop"], user["id"], body.innings, body.over, bucket,
                 stats.BUCKET_LABELS[bucket], now),
            )
            pred_id = cur.fetchone()["id"]
    except IntegrityError:
        raise HTTPException(409, "You already predicted this over")
    return {
        "id": pred_id,
        "matchId": match_id,
        "userId": user["id"],
        "innings": body.innings,
        "over": body.over,
        "bucket": bucket,
        "bucketLabel": stats.BUCKET_LABELS[bucket],
        "score": 0,
        "scored": False,
        "createdAt": now,
    }


@app.get("/api/matches/{match_id}/predictions/mine")
def my_predictions(match_id: str, user: dict = Depends(get_current_user)):
    match = _match_or_404(match_id)
    ctx = stats.prediction_context(match)
    with session() as conn:
        rows = conn.execute(
            """SELECT id, innings, over, bucket, bucket_label, score, scored, created_at
               FROM predictions WHERE match_id=? AND loop=? AND user_id=?
               ORDER BY innings, over""",
            (match_id, match["loop"], user["id"]),
        ).fetchall()
        total = conn.execute(
            "SELECT COALESCE(SUM(score),0) AS pts FROM predictions WHERE match_id=? AND user_id=?",
            (match_id, user["id"]),
        ).fetchone()["pts"]
    return {
        "context": ctx,
        "predictions": [
            {
                "id": r["id"],
                "innings": r["innings"],
                "over": r["over"],
                "bucket": r["bucket"],
                "bucketLabel": r["bucket_label"],
                "score": r["score"],
                "scored": bool(r["scored"]),
                "createdAt": r["created_at"],
            }
            for r in rows
        ],
        "points": int(total),
    }


@app.get("/api/matches/{match_id}/leaderboard")
def get_leaderboard(match_id: str):
    _match_or_404(match_id)
    return stats.leaderboard(match_id)


# ---------------------------------------------------------------------------
# Fan chat
# ---------------------------------------------------------------------------

@app.get("/api/matches/{match_id}/chat")
def get_chat(match_id: str):
    _match_or_404(match_id)
    with session() as conn:
        rows = conn.execute(
            "SELECT * FROM chat_messages WHERE match_id=? ORDER BY id DESC LIMIT 60", (match_id,)
        ).fetchall()
    messages = [
        {"id": r["id"], "userId": r["user_id"], "name": r["name"], "text": r["text"], "createdAt": r["created_at"]}
        for r in reversed(rows)
    ]
    return {"messages": messages}


@app.post("/api/matches/{match_id}/chat")
async def post_chat(match_id: str, body: ChatBody, user: dict = Depends(get_current_user)):
    _match_or_404(match_id)
    text = " ".join(body.text.split())
    if not text:
        raise HTTPException(400, "Message cannot be empty")
    if len(text) > 300:
        raise HTTPException(400, "Message is too long (max 300 characters)")

    # Rate limit: 5 messages per 10 seconds per user.
    now_dt = datetime.now(timezone.utc)
    cutoff = (now_dt - timedelta(seconds=CHAT_RATE_WINDOW_SECONDS)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    with session() as conn:
        recent = conn.execute(
            "SELECT COUNT(*) AS c FROM chat_messages WHERE user_id=? AND created_at>?", (user["id"], cutoff)
        ).fetchone()["c"]
    if recent >= CHAT_RATE_LIMIT:
        raise HTTPException(
            429,
            "Slow down! You can send 5 messages every 10 seconds.",
            headers={"Retry-After": str(CHAT_RATE_WINDOW_SECONDS)},
        )

    # AI moderation: blocks abuse with HTTP 422.
    allowed, reason = await ai.moderate_text(text)
    if not allowed:
        raise HTTPException(422, f"Message blocked by AI moderation ({reason}). Please keep chat respectful.")

    now = utcnow()
    with transaction() as conn:
        cur = conn.execute(
            "INSERT INTO chat_messages (match_id, user_id, name, text, created_at) VALUES (?,?,?,?,?) RETURNING id",
            (match_id, user["id"], user["name"], text, now),
        )
        message = {
            "id": cur.fetchone()["id"],
            "matchId": match_id,
            "userId": user["id"],
            "name": user["name"],
            "text": text,
            "createdAt": now,
        }
    await hub.publish(match_id, {"type": "chat", "matchId": match_id, "message": message})
    return message


# ---------------------------------------------------------------------------
# Ask the match
# ---------------------------------------------------------------------------

@app.post("/api/matches/{match_id}/ask")
async def ask_match(match_id: str, body: AskBody):
    match = _match_or_404(match_id)
    question = body.question.strip()
    if not question:
        raise HTTPException(400, "Question cannot be empty")
    if len(question) > 400:
        raise HTTPException(400, "Question is too long")
    facts = await asyncio.to_thread(stats.build_facts, match)
    result = await ai.answer_question(question, facts)
    return {"answer": result["answer"], "source": result["source"], "grounded": True}


# ---------------------------------------------------------------------------
# Admin simulate
# ---------------------------------------------------------------------------

@app.post("/api/matches/{match_id}/simulate")
async def simulate(match_id: str, body: Optional[SimulateBody] = None, _admin: dict = Depends(require_admin)):
    _match_or_404(match_id)
    if match_id != DEMO_ID or simulator is None:
        raise HTTPException(400, "Only the demo match has a live simulator")
    action = (body.action if body else "step").strip().lower()
    if action == "stop":
        simulator.running = False
        return {"running": False}
    if action == "start":
        simulator.running = True
        return {"running": True}
    if action != "step":
        raise HTTPException(400, "action must be step, start or stop")
    event = await simulator.step()
    return event


# ---------------------------------------------------------------------------
# WebSocket: replay missed balls, then live feed
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    qp = websocket.query_params
    match_id = qp.get("matchId") or qp.get("match_id") or DEMO_ID
    try:
        since = int(qp.get("since") or 0)
    except ValueError:
        since = 0
    await websocket.accept()

    # Subscribe BEFORE any lookup so no ball can slip between replay and live.
    queue = hub.subscribe(match_id)
    match = await asyncio.to_thread(stats.get_match, match_id)
    if not match:
        hub.unsubscribe(match_id, queue)
        await websocket.send_text(json.dumps({"type": "error", "message": "Match not found"}))
        await websocket.close(code=4404)
        return

    async def sender():
        last = since
        # Only hit the database when the client really missed balls.
        rows = []
        latest = await asyncio.to_thread(stats.last_seq, match_id)
        if since < latest:
            rows = await asyncio.to_thread(stats.balls_since, match_id, since)
        for row in rows:
            event = stats.row_to_event(row)
            if event["seq"] <= last:
                continue
            await websocket.send_text(json.dumps(event, separators=(",", ":")))
            last = event["seq"]
        while True:
            event = await queue.get()
            if event.get("type") == "ball":
                if event["seq"] <= last:
                    continue
                last = event["seq"]
            await websocket.send_text(json.dumps(event, separators=(",", ":")))

    async def receiver():
        try:
            while True:
                await websocket.receive_text()  # ignore client chatter, detect disconnect
        except Exception:
            return

    s_task = asyncio.create_task(sender())
    r_task = asyncio.create_task(receiver())
    try:
        done, pending = await asyncio.wait({s_task, r_task}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in pending:
            try:
                await task
            except Exception:
                pass
        for task in done:
            if not task.cancelled():
                try:
                    task.exception()
                except Exception:
                    pass
    finally:
        hub.unsubscribe(match_id, queue)


# ---------------------------------------------------------------------------
# Optional: serve the built frontend from the same origin
# ---------------------------------------------------------------------------

_FRONTEND_DIST = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend", "dist"))
if os.path.isdir(_FRONTEND_DIST):
    app.mount("/", StaticFiles(directory=_FRONTEND_DIST, html=True), name="frontend")
