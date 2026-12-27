"""SQLite storage layer for Krikbuzz Live.

Uses only the Python standard library so the app has no external database
dependency. WAL mode plus BEGIN IMMEDIATE transactions keep concurrent API
requests and the ball simulator consistent.
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "krikbuzz_live.db"))


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def session():
    """Read-friendly connection (autocommit)."""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction():
    """Write transaction with an immediate write lock."""
    conn = connect()
    try:
        conn.execute("BEGIN IMMEDIATE")
        yield conn
        conn.execute("COMMIT")
    except BaseException:
        try:
            conn.execute("ROLLBACK")
        except Exception:
            pass
        raise
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'fan',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS matches (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'live',
    venue TEXT NOT NULL DEFAULT '',
    team_a TEXT NOT NULL,
    team_b TEXT NOT NULL,
    team_a_short TEXT NOT NULL,
    team_b_short TEXT NOT NULL,
    loop INTEGER NOT NULL DEFAULT 0,
    start_time TEXT,
    result TEXT,
    match_type TEXT NOT NULL DEFAULT 'T20',
    series TEXT NOT NULL DEFAULT '',
    team_a_score TEXT,
    team_b_score TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS balls (
    match_id TEXT NOT NULL,
    seq INTEGER NOT NULL,
    loop INTEGER NOT NULL,
    innings INTEGER NOT NULL,
    over INTEGER NOT NULL,
    ball_in_over INTEGER NOT NULL,
    legal INTEGER NOT NULL DEFAULT 1,
    runs INTEGER NOT NULL DEFAULT 0,
    bat_runs INTEGER NOT NULL DEFAULT 0,
    extras INTEGER NOT NULL DEFAULT 0,
    extra_type TEXT,
    wicket INTEGER NOT NULL DEFAULT 0,
    wicket_type TEXT,
    dismissed TEXT,
    batter TEXT NOT NULL,
    non_striker TEXT NOT NULL,
    bowler TEXT NOT NULL,
    over_label TEXT NOT NULL,
    commentary TEXT NOT NULL DEFAULT '',
    commentary_source TEXT NOT NULL DEFAULT 'rules',
    scorecard TEXT NOT NULL DEFAULT '{}',
    innings_ended INTEGER NOT NULL DEFAULT 0,
    match_ended INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    PRIMARY KEY (match_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_balls_loop ON balls (match_id, loop, innings, over);

CREATE TABLE IF NOT EXISTS predictions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id TEXT NOT NULL,
    loop INTEGER NOT NULL,
    user_id TEXT NOT NULL,
    innings INTEGER NOT NULL,
    over INTEGER NOT NULL,
    bucket INTEGER NOT NULL,
    bucket_label TEXT NOT NULL,
    score INTEGER NOT NULL DEFAULT 0,
    scored INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    UNIQUE (match_id, loop, user_id, innings, over)
);
CREATE INDEX IF NOT EXISTS idx_predictions_over ON predictions (match_id, loop, innings, over, scored);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    match_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    name TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chat_match ON chat_messages (match_id, id);
CREATE INDEX IF NOT EXISTS idx_chat_user_time ON chat_messages (user_id, created_at);

CREATE TABLE IF NOT EXISTS reminders (
    user_id TEXT NOT NULL,
    match_id TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, match_id)
);

CREATE TABLE IF NOT EXISTS innings_summaries (
    match_id TEXT NOT NULL,
    loop INTEGER NOT NULL,
    innings INTEGER NOT NULL,
    text TEXT NOT NULL,
    highlights TEXT NOT NULL DEFAULT '[]',
    source TEXT NOT NULL DEFAULT 'rules',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (match_id, loop, innings)
);
"""


MATCH_MIGRATIONS = {
    "start_time": "TEXT",
    "result": "TEXT",
    "match_type": "TEXT NOT NULL DEFAULT 'T20'",
    "series": "TEXT NOT NULL DEFAULT ''",
    "team_a_score": "TEXT",
    "team_b_score": "TEXT",
}


def init_db() -> None:
    with session() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
    with session() as conn:
        conn.executescript(SCHEMA)
        # Old databases need the new match columns.
        existing = {r["name"] for r in conn.execute("PRAGMA table_info(matches)").fetchall()}
        for column, decl in MATCH_MIGRATIONS.items():
            if column not in existing:
                conn.execute(f"ALTER TABLE matches ADD COLUMN {column} {decl}")
