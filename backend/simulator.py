"""Ball simulator that drives the always-live demo match.

One delivery is emitted every SIM_INTERVAL_SECONDS (default 2.5s, always under
3s). The match is two T20 innings and loops forever; sequence numbers keep
increasing across loops so reconnecting clients never see a seq go backwards.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os

import ai
import stats
from db import session, transaction, utcnow
from teams import TEAM_A, TEAM_B

log = logging.getLogger("krikbuzz.simulator")

OUTCOMES = [0, 1, 2, 3, 4, 6, "W"]
OUTCOME_WEIGHTS = [0.36, 0.31, 0.10, 0.015, 0.115, 0.052, 0.048]
WICKET_TYPES = ["bowled", "caught", "lbw", "stumped", "run out"]
WICKET_WEIGHTS = [0.28, 0.42, 0.12, 0.06, 0.12]


def _empty_batter() -> dict:
    return {"runs": 0, "balls": 0, "fours": 0, "sixes": 0}


class InningsState:
    def __init__(self, number: int, batting: dict, bowling: dict, target: int | None):
        self.number = number
        self.batting = batting
        self.bowling = bowling
        self.target = target
        self.runs = 0
        self.wickets = 0
        self.legal_balls = 0
        self.striker_idx = 0
        self.non_striker_idx = 1
        self.next_idx = 2
        self.batter_stats = {i: _empty_batter() for i in range(11)}
        self.bowler_stats: dict[str, dict] = {}
        self.bowler = None
        self.prev_bowler = None
        self.bowler_slot = 0
        self.over_runs = 0
        self.this_over: list[str] = []
        self.partnership = {"runs": 0, "balls": 0}
        self.fow: list[dict] = []
        self.over_buckets: dict[int, dict] = {}


class Simulator:
    def __init__(self, hub, match_id: str = "demo"):
        self.hub = hub
        self.match_id = match_id
        self.loop = 0
        self.st: InningsState | None = None
        self.lock = asyncio.Lock()
        self.running = True
        self._tasks: set[asyncio.Task] = set()
        self._rng = __import__("random").Random()
        self._last_llm_ball_at = 0.0

    # -- lifecycle ---------------------------------------------------------
    def reset_loop(self) -> None:
        """Start a fresh loop (new match instance) with a fresh innings 1."""
        with session() as conn:
            row = conn.execute("SELECT loop FROM matches WHERE id=?", (self.match_id,)).fetchone()
        if not row:
            raise RuntimeError("demo match missing")
        self.loop = int(row["loop"])
        self._setup_innings(1)

    async def run(self, interval: float) -> None:
        while True:
            await asyncio.sleep(interval)
            if not self.running:
                continue
            try:
                await self.step()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("simulator step failed")

    def _spawn(self, coro) -> None:
        task = asyncio.create_task(coro)
        self._tasks.add(task)

        def _done(t: asyncio.Task) -> None:
            self._tasks.discard(t)
            if not t.cancelled() and t.exception():
                log.warning("background AI task failed: %s", t.exception())

        task.add_done_callback(_done)

    # -- state helpers -----------------------------------------------------
    def _setup_innings(self, number: int, target: int | None = None) -> None:
        if number == 1:
            batting, bowling = TEAM_A, TEAM_B
        else:
            batting, bowling = TEAM_B, TEAM_A
        st = InningsState(number, batting, bowling, target)
        self.st = st
        self._pick_bowler(st)

    def _pick_bowler(self, st: InningsState) -> None:
        bowlers = st.bowling["bowlers"]
        slot = st.bowler_slot
        name = bowlers[slot % len(bowlers)]
        if name == st.prev_bowler:
            slot += 1
            name = bowlers[slot % len(bowlers)]
        st.bowler_slot = slot + 1
        st.bowler = name
        st.bowler_stats.setdefault(name, {"runs": 0, "balls": 0, "wickets": 0})

    def _scorecard_snapshot(self, st: InningsState, innings_ended: bool, match_ended: bool) -> dict:
        striker_name = st.batting["players"][st.striker_idx]
        non_name = st.batting["players"][st.non_striker_idx]
        s_stats = st.batter_stats[st.striker_idx]
        n_stats = st.batter_stats[st.non_striker_idx]
        b_stats = st.bowler_stats.get(st.bowler, {"runs": 0, "balls": 0, "wickets": 0})
        legal = st.legal_balls
        overs = stats.overs_text(legal)
        rr = stats.round2(st.runs / (legal / 6)) if legal else 0.0
        balls_remaining = max(0, 120 - legal)
        runs_needed = None
        rrr = None
        if st.target is not None:
            runs_needed = max(0, st.target - st.runs)
            rrr = stats.round2(runs_needed / (balls_remaining / 6)) if balls_remaining > 0 else 0.0
        return {
            "innings": st.number,
            "battingTeam": st.batting["name"],
            "bowlingTeam": st.bowling["name"],
            "battingShort": st.batting["short"],
            "bowlingShort": st.bowling["short"],
            "runs": st.runs,
            "wickets": st.wickets,
            "legalBalls": legal,
            "overs": overs,
            "runRate": rr,
            "target": st.target,
            "runsNeeded": runs_needed,
            "ballsRemaining": balls_remaining,
            "requiredRunRate": rrr,
            "striker": {"name": striker_name, "runs": s_stats["runs"], "balls": s_stats["balls"]},
            "nonStriker": {"name": non_name, "runs": n_stats["runs"], "balls": n_stats["balls"]},
            "bowler": {
                "name": st.bowler,
                "wickets": b_stats["wickets"],
                "runs": b_stats["runs"],
                "overs": stats.overs_text(b_stats["balls"]),
            },
            "thisOver": list(st.this_over[-8:]),
            "partnership": dict(st.partnership),
            "fallOfWickets": list(st.fow),
            "recentOvers": [
                {"over": idx, "runs": st.over_buckets[idx]["runs"], "wickets": st.over_buckets[idx]["wickets"]}
                for idx in sorted(st.over_buckets)[-5:]
            ],
            "inningsEnded": innings_ended,
            "matchEnded": match_ended,
        }

    # -- one delivery ------------------------------------------------------
    async def step(self) -> dict:
        async with self.lock:
            if self.st is None:
                self.reset_loop()
            return await self._emit_next()

    async def _emit_next(self) -> dict:
        st = self.st
        rng = self._rng
        over_index = st.legal_balls // 6
        ball_in_over = (st.legal_balls % 6) + 1
        over_label = f"{over_index}.{ball_in_over}"
        batter = st.batting["players"][st.striker_idx]
        non_striker = st.batting["players"][st.non_striker_idx]
        bowler = st.bowler

        legal = True
        bat_runs = 0
        extras = 0
        extra_type = None
        wicket = False
        wicket_type = None
        dismissed = None
        dismissed_idx = None

        roll = rng.random()
        if roll < 0.030:
            extra_type = "wide"
            extras = 1
            legal = False
        elif roll < 0.045:
            extra_type = "noball"
            extras = 1
            legal = False
        elif roll < 0.060:
            extra_type = "legbye"
            extras = 1
            legal = True
        else:
            outcome = rng.choices(OUTCOMES, weights=OUTCOME_WEIGHTS, k=1)[0]
            if outcome == "W":
                wicket = True
                wicket_type = rng.choices(WICKET_TYPES, weights=WICKET_WEIGHTS, k=1)[0]
                dismissed_idx = st.striker_idx
                if wicket_type == "run out" and rng.random() < 0.3:
                    dismissed_idx = st.non_striker_idx
                dismissed = st.batting["players"][dismissed_idx]
            else:
                bat_runs = int(outcome)

        runs = bat_runs + extras
        if extra_type == "wide":
            symbol = "wd"
        elif extra_type == "noball":
            symbol = "nb"
        elif extra_type == "legbye":
            symbol = "lb"
        elif wicket:
            symbol = "W"
        else:
            symbol = str(runs)

        # --- apply to state ---
        st.runs += runs
        st.over_runs += runs
        st.this_over.append(symbol)
        bucket = st.over_buckets.setdefault(over_index, {"runs": 0, "wickets": 0})
        bucket["runs"] += runs

        if legal:
            st.legal_balls += 1
            bat_stats = st.batter_stats[st.striker_idx]
            bat_stats["balls"] += 1
            if extra_type is None and bat_runs:
                bat_stats["runs"] += bat_runs
                if bat_runs == 4:
                    bat_stats["fours"] += 1
                elif bat_runs == 6:
                    bat_stats["sixes"] += 1

        bw = st.bowler_stats.setdefault(st.bowler, {"runs": 0, "balls": 0, "wickets": 0})
        if extra_type in ("legbye", "bye"):
            bw["runs"] += 0
        else:
            bw["runs"] += runs
        if legal:
            bw["balls"] += 1

        if wicket:
            st.wickets += 1
            bucket["wickets"] += 1
            if wicket_type != "run out":
                bw["wickets"] += 1
            st.partnership = {"runs": 0, "balls": 0}
            st.fow.append(
                {
                    "score": st.runs,
                    "wicket": st.wickets,
                    "batter": dismissed,
                    "overLabel": over_label,
                    "wicketType": wicket_type,
                }
            )
            if st.next_idx <= 10:
                new_idx = st.next_idx
                st.next_idx += 1
                if dismissed_idx == st.striker_idx:
                    st.striker_idx = new_idx
                else:
                    st.non_striker_idx = new_idx
        else:
            st.partnership["runs"] += runs
            if legal:
                st.partnership["balls"] += 1

        swap_runs = bat_runs + (extras if extra_type == "legbye" else 0)
        if legal and not wicket and swap_runs % 2 == 1:
            st.striker_idx, st.non_striker_idx = st.non_striker_idx, st.striker_idx

        innings_ended = (
            st.wickets >= 10
            or st.legal_balls >= 120
            or (st.target is not None and st.runs >= st.target)
        )
        over_ended = (st.legal_balls > 0 and st.legal_balls % 6 == 0) or innings_ended
        match_ended = innings_ended and st.number == 2

        if over_ended and not innings_ended:
            st.striker_idx, st.non_striker_idx = st.non_striker_idx, st.striker_idx
            st.prev_bowler = st.bowler
            self._pick_bowler(st)

        snapshot = self._scorecard_snapshot(st, innings_ended, match_ended)

        # --- persist ---
        now = utcnow()
        ball_fields = {
            "overLabel": over_label,
            "batter": batter,
            "bowler": bowler,
            "runs": runs,
            "batRuns": bat_runs,
            "extras": extras,
            "extraType": extra_type,
            "wicket": wicket,
            "wicketType": wicket_type,
        }
        commentary = ai.commentary_fallback({"seq": 0, **ball_fields})
        with transaction() as conn:
            seq_row = conn.execute(
                "SELECT COALESCE(MAX(seq),0)+1 AS s FROM balls WHERE match_id=?", (self.match_id,)
            ).fetchone()
            seq = int(seq_row["s"])
            commentary = ai.commentary_fallback({"seq": seq, **ball_fields})
            conn.execute(
                """
                INSERT INTO balls (
                    match_id, seq, loop, innings, over, ball_in_over, legal, runs, bat_runs,
                    extras, extra_type, wicket, wicket_type, dismissed, batter, non_striker, bowler,
                    over_label, commentary, commentary_source, scorecard, innings_ended, match_ended, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    self.match_id, seq, self.loop, st.number, over_index, ball_in_over,
                    1 if legal else 0, runs, bat_runs, extras, extra_type, 1 if wicket else 0,
                    wicket_type, dismissed, batter, non_striker, bowler, over_label, commentary,
                    "rules", json.dumps(snapshot, separators=(",", ":")),
                    1 if innings_ended else 0, 1 if match_ended else 0, now,
                ),
            )

        stats.note_seq(self.match_id, seq)

        event = {
            "type": "ball",
            "seq": seq,
            "matchId": self.match_id,
            "loop": self.loop,
            "innings": st.number,
            "over": over_index,
            "ballInOver": ball_in_over,
            "overLabel": over_label,
            "legal": legal,
            "runs": runs,
            "batRuns": bat_runs,
            "extras": extras,
            "extraType": extra_type,
            "wicket": wicket,
            "wicketType": wicket_type,
            "dismissed": dismissed,
            "batter": batter,
            "nonStriker": non_striker,
            "bowler": bowler,
            "commentary": commentary,
            "commentarySource": "rules",
            "scorecard": snapshot,
            "createdAt": now,
        }

        # --- fan out immediately (never wait for AI) ---
        await self.hub.publish(self.match_id, event)

        # --- AI commentary upgrade in the background ---
        # Free LLM tiers have low rate limits, so ask the model for a line at
        # most once every LLM_COMMENTARY_EVERY seconds. Other balls keep the
        # rules line. This avoids 429 errors and keeps the feed fast.
        if ai.llm_enabled():
            now_mono = asyncio.get_running_loop().time()
            if now_mono - self._last_llm_ball_at >= 6.0:
                self._last_llm_ball_at = now_mono
                self._spawn(self._upgrade_commentary(event))

        # --- prediction scoring when the over ends ---
        if over_ended:
            await self._score_predictions(st.number, over_index, st.over_runs)
            st.over_runs = 0
            st.this_over = []

        # --- innings / match transitions ---
        if innings_ended:
            await self._finish_innings(st, match_ended)

        return event

    async def _score_predictions(self, innings_no: int, over_index: int, over_runs: int) -> None:
        bucket = stats.bucket_for_runs(over_runs)
        settled = 0
        with transaction() as conn:
            rows = conn.execute(
                "SELECT id, bucket FROM predictions WHERE match_id=? AND loop=? AND innings=? AND over=? AND scored=0",
                (self.match_id, self.loop, innings_no, over_index),
            ).fetchall()
            for row in rows:
                points = stats.bucket_points(int(row["bucket"]), bucket)
                conn.execute("UPDATE predictions SET score=?, scored=1 WHERE id=?", (points, row["id"]))
                settled += 1
        if settled:
            await self.hub.publish(
                self.match_id,
                {
                    "type": "predictions_scored",
                    "matchId": self.match_id,
                    "loop": self.loop,
                    "innings": innings_no,
                    "over": over_index,
                    "runs": over_runs,
                    "bucket": bucket,
                    "bucketLabel": stats.BUCKET_LABELS[bucket],
                    "settled": settled,
                },
            )

    async def _finish_innings(self, st: InningsState, match_ended: bool) -> None:
        loop_at_end = self.loop
        innings_no = st.number
        facts = stats.innings_facts(self.match_id, loop_at_end, innings_no)
        if facts:
            text, highlights = ai.summary_fallback(
                facts["team"], facts["runs"], facts["wickets"], facts["overs"],
                facts["topBatter"], facts["topBowler"], facts["fours"], facts["sixes"],
                facts["extras"], facts["runRate"],
            )
            await self._store_and_publish_summary(loop_at_end, innings_no, text, highlights, "rules", facts)
            if ai.llm_enabled():
                self._spawn(self._upgrade_summary(loop_at_end, innings_no, facts))

        if not match_ended:
            self._setup_innings(2, target=st.runs + 1)
            return

        # Loop the match forever: new loop, seq keeps increasing.
        with transaction() as conn:
            row = conn.execute("SELECT loop FROM matches WHERE id=?", (self.match_id,)).fetchone()
            new_loop = int(row["loop"]) + 1
            conn.execute(
                "UPDATE matches SET loop=?, updated_at=? WHERE id=?", (new_loop, utcnow(), self.match_id)
            )
        self.loop = new_loop
        self._setup_innings(1)
        await self.hub.publish(
            self.match_id,
            {
                "type": "match_reset",
                "matchId": self.match_id,
                "loop": new_loop,
                "previousLoop": loop_at_end,
                "scorecard": self._scorecard_snapshot(self.st, False, False),
            },
        )

    async def _store_and_publish_summary(
        self, loop: int, innings_no: int, text: str, highlights: list[str], source: str, facts: dict | None
    ) -> None:
        now = utcnow()
        with transaction() as conn:
            conn.execute(
                """
                INSERT INTO innings_summaries (match_id, loop, innings, text, highlights, source, updated_at)
                VALUES (?,?,?,?,?,?,?)
                ON CONFLICT(match_id, loop, innings) DO UPDATE SET
                    text=excluded.text, highlights=excluded.highlights,
                    source=excluded.source, updated_at=excluded.updated_at
                """,
                (self.match_id, loop, innings_no, text, json.dumps(highlights), source, now),
            )
        await self.hub.publish(
            self.match_id,
            {
                "type": "innings_summary",
                "matchId": self.match_id,
                "loop": loop,
                "innings": innings_no,
                "text": text,
                "highlights": highlights,
                "source": source,
                "facts": facts,
            },
        )

    async def _upgrade_commentary(self, event: dict) -> None:
        text = await ai.commentary_llm(event)
        if not text:
            return
        with transaction() as conn:
            conn.execute(
                "UPDATE balls SET commentary=?, commentary_source='llm' WHERE match_id=? AND seq=?",
                (text, self.match_id, event["seq"]),
            )
        await self.hub.publish(
            self.match_id,
            {
                "type": "commentary",
                "matchId": self.match_id,
                "seq": event["seq"],
                "loop": event["loop"],
                "text": text,
                "source": "llm",
            },
        )

    async def _upgrade_summary(self, loop: int, innings_no: int, facts: dict) -> None:
        result = await ai.summary_llm(facts)
        if not result:
            return
        text, highlights = result
        await self._store_and_publish_summary(loop, innings_no, text, highlights, "llm", facts)
