"""End-to-end contract tests against a real uvicorn process.

Covers the required contract, realtime fan-out to 50 WebSocket clients within
1 second, reconnect replay, prediction locking/scoring, chat rate limit and
moderation, grounded Ask answers, admin-only simulate and the looping match.
"""
import asyncio
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from datetime import datetime, timezone

import httpx
import websockets

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
ADMIN_EMAIL = "admin@krikbuzz.live"
ADMIN_PASSWORD = "Admin@12345"
SIM_INTERVAL = 0.6


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def parse_iso(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def unique_email(tag="fan"):
    return f"{tag}-{uuid.uuid4().hex[:10]}@test.krikbuzz"


def run_async(coro):
    return asyncio.run(coro)


class LiveServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port = free_port()
        cls.base = f"http://127.0.0.1:{cls.port}"
        cls.ws_base = f"ws://127.0.0.1:{cls.port}/ws"
        cls.tmpdir = tempfile.mkdtemp(prefix="krikbuzz-test-")
        env = os.environ.copy()
        env.update(
            {
                "DB_PATH": os.path.join(cls.tmpdir, "test.db"),
                "SIM_INTERVAL_SECONDS": str(SIM_INTERVAL),
                "JWT_SECRET": "test-secret",
                "ADMIN_EMAIL": ADMIN_EMAIL,
                "ADMIN_PASSWORD": ADMIN_PASSWORD,
            }
        )
        for key in ("LLM_API_KEY", "OPENROUTER_API_KEY", "GROQ_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "REDIS_URL"):
            env.pop(key, None)
        cls.log_path = os.path.join(cls.tmpdir, "server.log")
        cls.log_file = open(cls.log_path, "w", encoding="utf-8")
        cls.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", str(cls.port)],
            cwd=BACKEND,
            env=env,
            stdout=cls.log_file,
            stderr=subprocess.STDOUT,
        )
        cls.client = httpx.Client(base_url=cls.base, timeout=15)
        deadline = time.time() + 25
        while time.time() < deadline:
            if cls.proc.poll() is not None:
                break
            try:
                r = cls.client.get("/api/health")
                if r.status_code == 200:
                    break
            except Exception:
                time.sleep(0.2)
        else:
            cls.tearDownClass()
            raise RuntimeError("Server did not start:\n" + cls.read_log())
        if cls.proc.poll() is not None:
            raise RuntimeError("Server exited early:\n" + cls.read_log())

    @classmethod
    def read_log(cls):
        try:
            cls.log_file.flush()
            with open(cls.log_path, "r", encoding="utf-8", errors="replace") as f:
                return f.read()
        except Exception:
            return ""

    @classmethod
    def tearDownClass(cls):
        try:
            cls.client.close()
        except Exception:
            pass
        if getattr(cls, "proc", None) and cls.proc.poll() is None:
            cls.proc.terminate()
            try:
                cls.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                cls.proc.kill()
        try:
            cls.log_file.close()
        except Exception:
            pass
        shutil.rmtree(cls.tmpdir, ignore_errors=True)

    # -- helpers -----------------------------------------------------------
    def signup(self, tag="fan", name=None):
        email = unique_email(tag)
        r = self.client.post(
            "/api/auth/signup",
            json={"email": email, "password": "secret123", "name": name or f"Fan {tag}"},
        )
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertIn("token", data)
        self.assertIn("user", data)
        return data

    def login_admin(self):
        r = self.client.post("/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def stop_sim(self, token):
        r = self.client.post("/api/matches/demo/simulate", json={"action": "stop"}, headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 200, r.text)

    def start_sim(self, token):
        r = self.client.post("/api/matches/demo/simulate", json={"action": "start"}, headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 200, r.text)

    def step(self, token):
        r = self.client.post("/api/matches/demo/simulate", json={"action": "step"}, headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def detail(self):
        r = self.client.get("/api/matches/demo")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def all_balls(self):
        r = self.client.get("/api/matches/demo/balls?since=0")
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()["balls"]

    # -- contract ----------------------------------------------------------
    def test_01_health(self):
        r = self.client.get("/api/health")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json(), {"status": "ok"})

    def test_02_auth_and_roles(self):
        fan = self.signup("fan", "Test Fan")
        self.assertEqual(fan["user"]["role"], "fan")
        token = fan["token"]

        # login works, wrong password rejected
        r = self.client.post("/api/auth/login", json={"email": fan["user"]["email"], "password": "secret123"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["user"]["id"], fan["user"]["id"])
        r = self.client.post("/api/auth/login", json={"email": fan["user"]["email"], "password": "wrong-pass"})
        self.assertEqual(r.status_code, 401)

        # duplicate signup rejected
        r = self.client.post("/api/auth/signup", json={"email": fan["user"]["email"], "password": "secret123", "name": "Dup"})
        self.assertEqual(r.status_code, 409)

        # bearer auth required
        self.assertEqual(self.client.get("/api/auth/me").status_code, 401)
        self.assertEqual(self.client.get("/api/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code, 401)
        r = self.client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["user"]["role"], "fan")

        # roles enforced on server: fan cannot simulate
        r = self.client.post("/api/matches/demo/simulate", json={}, headers={"Authorization": f"Bearer {token}"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.post("/api/matches/demo/simulate", json={}).status_code, 401)

        # admin can simulate and gets a sequenced ball
        admin = self.login_admin()
        self.assertEqual(admin["user"]["role"], "admin")
        r = self.client.post("/api/matches/demo/simulate", json={}, headers={"Authorization": f"Bearer {admin['token']}"})
        self.assertEqual(r.status_code, 200, r.text)
        ev = r.json()
        self.assertEqual(ev["type"], "ball")
        self.assertIsInstance(ev["seq"], int)

    def test_03_matches_and_balls_scorecard(self):
        r = self.client.get("/api/matches")
        self.assertEqual(r.status_code, 200)
        matches = r.json()
        self.assertIsInstance(matches, list)
        ids = [m["id"] for m in matches]
        self.assertIn("demo", ids)
        demo = next(m for m in matches if m["id"] == "demo")
        self.assertEqual(demo["status"], "live")
        self.assertIn("scorecard", demo)

        balls = self.all_balls()
        self.assertGreater(len(balls), 0)
        seqs = [b["seq"] for b in balls]
        self.assertEqual(seqs, sorted(seqs))
        self.assertEqual(len(seqs), len(set(seqs)))

        # since returns only balls after seq
        mid = seqs[len(seqs) // 2]
        r = self.client.get(f"/api/matches/demo/balls?since={mid}")
        self.assertEqual(r.status_code, 200)
        tail = r.json()["balls"]
        self.assertTrue(all(b["seq"] > mid for b in tail))
        self.assertEqual([b["seq"] for b in tail], [s for s in seqs if s > mid])

        # scorecard arithmetic is correct to the ball
        last = balls[-1]
        loop = last["loop"]
        innings = last["innings"]
        loop_balls = [b for b in balls if b["loop"] == loop and b["innings"] == innings]
        snap = last["scorecard"]
        self.assertEqual(snap["runs"], sum(b["runs"] for b in loop_balls))
        self.assertEqual(snap["wickets"], sum(1 for b in loop_balls if b["wicket"]))
        legal = sum(1 for b in loop_balls if b["legal"])
        self.assertEqual(snap["legalBalls"], legal)
        self.assertEqual(snap["overs"], f"{legal // 6}.{legal % 6}")
        if legal > 0:
            self.assertAlmostEqual(snap["runRate"], round(snap["runs"] / (legal / 6), 2), places=2)
        for b in loop_balls:
            self.assertIn("commentary", b)
            self.assertTrue(b["commentary"])

        # previous balls with the same seq replay identically through DB
        r = self.client.get(f"/api/matches/demo/balls?since={last['seq'] - 1}")
        replayed = r.json()["balls"][0]
        self.assertEqual(replayed["scorecard"]["runs"], snap["runs"])

    def test_04_realtime_fanout_50_clients_and_reconnect_replay(self):
        since = self.detail()["lastSeq"]

        async def fanout():
            n = 50
            results = [None] * n
            opened = asyncio.Event()
            counter = {"c": 0}

            async def client(idx):
                url = f"{self.ws_base}?matchId=demo&since={since}"
                async with websockets.connect(url, open_timeout=10, max_size=2 ** 20) as ws:
                    counter["c"] += 1
                    if counter["c"] == n:
                        opened.set()
                    await asyncio.wait_for(opened.wait(), timeout=15)
                    t_open = datetime.now(timezone.utc)
                    got = []
                    deadline = asyncio.get_event_loop().time() + 12
                    while len(got) < 2 and asyncio.get_event_loop().time() < deadline:
                        raw = await asyncio.wait_for(ws.recv(), timeout=12)
                        msg = json.loads(raw)
                        if msg.get("type") != "ball":
                            continue
                        created = parse_iso(msg["createdAt"])
                        if created >= t_open:
                            latency = (datetime.now(timezone.utc) - created).total_seconds()
                            got.append((msg["seq"], latency))
                    results[idx] = got

            await asyncio.gather(*(client(i) for i in range(n)))
            return results

        results = run_async(fanout())
        for i, got in enumerate(results):
            self.assertGreaterEqual(len(got), 2, f"client {i} received: {got}")
        first_seqs = {got[0][0] for got in results}
        self.assertEqual(len(first_seqs), 1, "every client must get the same next ball")
        first_seq = first_seqs.pop()
        self.assertGreater(first_seq, since)
        max_latency = 0.0
        for got in results:
            self.assertGreater(got[1][0], got[0][0], "seq must increase")
            self.assertEqual(got[1][0], got[0][0] + 1, "no ball may be skipped")
            max_latency = max(max_latency, got[0][1], got[1][1])
        self.assertLess(max_latency, 1.0, f"fan-out latency {max_latency:.3f}s exceeded 1s")

        # --- reconnect replay ---
        async def replay():
            since2 = self.detail()["lastSeq"]
            url = f"{self.ws_base}?matchId=demo&since={since2}"
            async with websockets.connect(url, open_timeout=10, max_size=2 ** 20) as ws:
                seqs = []
                while len(seqs) < 2:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if msg.get("type") == "ball":
                        seqs.append(msg["seq"])
                self.assertEqual(seqs, [since2 + 1, since2 + 2])
                last_seen = seqs[-1]

            # while disconnected, wait until at least 2 more balls exist
            deadline = time.time() + 10
            while time.time() < deadline:
                if self.detail()["lastSeq"] >= last_seen + 2:
                    break
                time.sleep(0.1)
            self.assertGreaterEqual(self.detail()["lastSeq"], last_seen + 2)

            url = f"{self.ws_base}?matchId=demo&since={last_seen}"
            async with websockets.connect(url, open_timeout=10, max_size=2 ** 20) as ws:
                seqs = []
                while len(seqs) < 3:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if msg.get("type") == "ball":
                        seqs.append(msg["seq"])
                self.assertEqual(seqs[:2], [last_seen + 1, last_seen + 2], "missed balls replayed in order first")
                self.assertEqual(seqs[2], last_seen + 3)

        run_async(replay())

    def test_05_predictions_locking_scoring_and_leaderboard(self):
        admin = self.login_admin()["token"]
        self.stop_sim(admin)
        try:
            detail = self.detail()
            ctx = detail["predictionContext"]
            over = ctx["nextOver"]
            innings = ctx["innings"]
            loop = ctx["loop"]

            fans = [self.signup(f"pred{i}") for i in range(3)]
            buckets = ["0-5", "6-10", "11+"]
            headers = [{"Authorization": f"Bearer {f['token']}"} for f in fans]

            # unauthenticated rejected
            r = self.client.post("/api/matches/demo/predictions", json={"innings": innings, "over": over, "bucket": 0})
            self.assertEqual(r.status_code, 401)

            # invalid bucket rejected
            r = self.client.post(
                "/api/matches/demo/predictions", json={"innings": innings, "over": over, "bucket": "99"},
                headers=headers[0],
            )
            self.assertEqual(r.status_code, 400)

            # one prediction per fan per over (accepts label or index)
            for h, b in zip(headers, buckets):
                r = self.client.post(
                    "/api/matches/demo/predictions", json={"innings": innings, "over": over, "bucket": b}, headers=h
                )
                self.assertEqual(r.status_code, 200, r.text)
                self.assertIn(r.json()["bucketLabel"], buckets)
            r = self.client.post(
                "/api/matches/demo/predictions", json={"innings": innings, "over": over, "bucket": 1}, headers=headers[0]
            )
            self.assertEqual(r.status_code, 409, "duplicate prediction must be rejected")

            # complete the over (or innings) with admin steps
            for _ in range(30):
                ev = self.step(admin)
                if ev["loop"] != loop or ev["innings"] != innings or ev["over"] > over:
                    break
            else:
                self.fail("over did not complete")

            # expected scoring from stored balls
            balls = self.all_balls()
            over_balls = [b for b in balls if b["loop"] == loop and b["innings"] == innings and b["over"] == over]
            over_runs = sum(b["runs"] for b in over_balls)
            bucket = 0 if over_runs <= 5 else (1 if over_runs <= 10 else 2)
            expected = {}
            for f, idx in zip(fans, range(3)):
                pts = 10 if idx == bucket else (3 if abs(idx - bucket) == 1 else 0)
                expected[f["user"]["id"]] = pts

            r = self.client.get("/api/matches/demo/leaderboard")
            self.assertEqual(r.status_code, 200)
            board = r.json()
            self.assertIsInstance(board, list)
            by_user = {row["userId"]: row for row in board}
            for uid, pts in expected.items():
                self.assertIn(uid, by_user)
                self.assertEqual(by_user[uid]["points"], pts)
            self.assertEqual(board[0]["points"], 10, "one fan must get 10 points for the exact bucket")
            points_sorted = [row["points"] for row in board]
            self.assertEqual(points_sorted, sorted(points_sorted, reverse=True))

            # my predictions show settled result
            r = self.client.get("/api/matches/demo/predictions/mine", headers=headers[0])
            self.assertEqual(r.status_code, 200)
            mine = r.json()
            pred = next(p for p in mine["predictions"] if p["innings"] == innings and p["over"] == over)
            self.assertTrue(pred["scored"])
            self.assertEqual(pred["score"], expected[fans[0]["user"]["id"]])

            # locked once the over has started
            late = self.signup("late")
            r = self.client.post(
                "/api/matches/demo/predictions", json={"innings": innings, "over": over, "bucket": 0},
                headers={"Authorization": f"Bearer {late['token']}"},
            )
            self.assertEqual(r.status_code, 409, "prediction after the over started must be locked")
        finally:
            self.start_sim(admin)

    def test_06_chat_realtime_rate_limit_and_moderation(self):
        fan = self.signup("chat")
        headers = {"Authorization": f"Bearer {fan['token']}"}
        latest = self.detail()["lastSeq"]

        async def send_and_receive():
            url = f"{self.ws_base}?matchId=demo&since={latest}"
            async with websockets.connect(url, open_timeout=10, max_size=2 ** 20) as ws:
                text = f"Go Mumbai {uuid.uuid4().hex[:6]}"
                resp = await asyncio.to_thread(
                    self.client.post, "/api/matches/demo/chat", json={"text": text}, headers=headers
                )
                self.assertEqual(resp.status_code, 200, resp.text)
                deadline = asyncio.get_event_loop().time() + 5
                while asyncio.get_event_loop().time() < deadline:
                    msg = json.loads(await asyncio.wait_for(ws.recv(), timeout=5))
                    if msg.get("type") == "chat" and msg["message"]["text"] == text:
                        self.assertEqual(msg["message"]["userId"], fan["user"]["id"])
                        return
                self.fail("chat message was not broadcast over WebSocket")

        run_async(send_and_receive())

        # history endpoint contains the message
        r = self.client.get("/api/matches/demo/chat")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(any(m["userId"] == fan["user"]["id"] for m in r.json()["messages"]))

        # moderation blocks abuse with 422
        for bad in ["you are a fucking idiot", "saala chutiya kutta", "i will kill you"]:
            r = self.client.post("/api/matches/demo/chat", json={"text": bad}, headers=headers)
            self.assertEqual(r.status_code, 422, f"{bad} -> {r.status_code} {r.text}")

        # empty message rejected
        r = self.client.post("/api/matches/demo/chat", json={"text": "   "}, headers=headers)
        self.assertEqual(r.status_code, 400)

        # rate limit: 5 messages per 10 seconds
        fresh = self.signup("ratelimit")
        h2 = {"Authorization": f"Bearer {fresh['token']}"}
        codes = []
        for i in range(6):
            r = self.client.post("/api/matches/demo/chat", json={"text": f"cheer number {i} for the team"}, headers=h2)
            codes.append(r.status_code)
        self.assertEqual(codes[:5], [200] * 5, codes)
        self.assertEqual(codes[5], 429, codes)

    def test_07_ask_grounded_and_refuses(self):
        admin = self.login_admin()["token"]
        self.stop_sim(admin)
        try:
            balls = self.all_balls()
            detail = self.detail()
            loop = detail["loop"]
            loop_balls = [b for b in balls if b["loop"] == loop]

            # compute top scorer from stored ball data
            runs_by_batter = {}
            for b in loop_balls:
                if b["extraType"] is None:
                    runs_by_batter[b["batter"]] = runs_by_batter.get(b["batter"], 0) + b["batRuns"]
            top_name, top_runs = max(runs_by_batter.items(), key=lambda kv: kv[1])

            r = self.client.post("/api/matches/demo/ask", json={"question": "Who is the top scorer?"})
            self.assertEqual(r.status_code, 200)
            ans = r.json()["answer"]
            self.assertIsInstance(ans, str)
            self.assertIn(top_name, ans)
            self.assertIn(str(top_runs), ans)

            sc = detail["scorecard"]
            r = self.client.post("/api/matches/demo/ask", json={"question": "What is the current score?"})
            ans = r.json()["answer"]
            self.assertIn(f"{sc['runs']}/{sc['wickets']}", ans)
            self.assertIn(sc["overs"], ans)

            # unanswerable question is refused, not invented
            r = self.client.post("/api/matches/demo/ask", json={"question": "Who won the 2011 World Cup final?"})
            self.assertEqual(r.status_code, 200)
            ans = r.json()["answer"]
            self.assertIn("only answer", ans.lower())
            self.assertNotIn("2011", ans)

            r = self.client.post("/api/matches/demo/ask", json={"question": "   "})
            self.assertEqual(r.status_code, 400)
        finally:
            self.start_sim(admin)

    def test_08_full_match_loops_with_innings_summary(self):
        admin = self.login_admin()["token"]
        self.stop_sim(admin)
        try:
            detail = self.detail()
            loop = detail["loop"]
            start_seq = detail["lastSeq"]
            summaries_seen = None
            new_loop = loop
            for i in range(560):
                ev = self.step(admin)
                self.assertEqual(ev["type"], "ball")
                self.assertEqual(ev["seq"], start_seq + i + 1, "seq must increase by exactly one")

                if ev["scorecard"].get("inningsEnded") and ev["innings"] == 1 and summaries_seen is None:
                    r = self.client.get("/api/matches/demo/summaries")
                    self.assertEqual(r.status_code, 200)
                    data = r.json()["summaries"]
                    first = next((s for s in data if s["innings"] == 1), None)
                    self.assertIsNotNone(first, "innings 1 summary must exist")
                    self.assertEqual(len(first["highlights"]), 3)
                    self.assertTrue(first["text"])
                    summaries_seen = first

                after = self.detail()
                if after["loop"] != loop:
                    new_loop = after["loop"]
                    self.assertEqual(after["scorecard"]["runs"], 0)
                    self.assertEqual(after["scorecard"]["wickets"], 0)
                    self.assertEqual(after["innings"], 1)
                    break
            self.assertNotEqual(new_loop, loop, "match must loop after the second innings")
            self.assertIsNotNone(summaries_seen, "innings summary with 3 highlights must be produced")

            balls = self.all_balls()
            seqs = [b["seq"] for b in balls]
            self.assertEqual(seqs, list(range(1, len(seqs) + 1)), "seq must be contiguous across loops")
        finally:
            self.start_sim(admin)


if __name__ == "__main__":
    unittest.main(verbosity=2)
