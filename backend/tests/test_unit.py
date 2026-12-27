"""Unit tests for pure logic: scoring, grounding guardrails, moderation, answers."""
import os
import sys
import unittest

BACKEND = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

import ai  # noqa: E402
import stats  # noqa: E402


def sample_facts():
    return {
        "match": {"id": "demo", "name": "A vs B", "venue": "Wankhede Stadium, Mumbai", "status": "live",
                  "loop": 0, "innings": 2, "nextOver": 5, "lastSeq": 100},
        "teams": {"a": "Mumbai Mavericks", "b": "Chennai Chargers", "batting": "Chennai Chargers",
                  "bowling": "Mumbai Mavericks"},
        "squads": {
            "Mumbai Mavericks": ["Arjun Rathore", "Vikram Sen", "Karan Pillai"],
            "Chennai Chargers": ["Sanjay Iyer", "Karthik Menon", "Suresh Warrier"],
        },
        "score": {
            "innings": 2, "battingTeam": "Chennai Chargers", "bowlingTeam": "Mumbai Mavericks",
            "runs": 96, "wickets": 4, "legalBalls": 51, "overs": "8.3", "runRate": 11.29,
            "target": 161, "runsNeeded": 65, "ballsRemaining": 69, "requiredRunRate": 5.65,
            "striker": {"name": "Sanjay Iyer", "runs": 41, "balls": 27},
            "nonStriker": {"name": "Karthik Menon", "runs": 18, "balls": 14},
            "bowler": {"name": "Karan Pillai", "wickets": 2, "runs": 24, "overs": "3.3"},
            "partnership": {"runs": 30, "balls": 18},
            "thisOver": ["1", "4"],
        },
        "innings": [
            {"innings": 1, "team": "Mumbai Mavericks", "runs": 160, "wickets": 7, "overs": "20.0",
             "runRate": 8.0, "fours": 14, "sixes": 6, "extras": 9},
            {"innings": 2, "team": "Chennai Chargers", "runs": 96, "wickets": 4, "overs": "8.3",
             "runRate": 11.29, "fours": 10, "sixes": 3, "extras": 4},
        ],
        "players": {
            "Arjun Rathore": {"name": "Arjun Rathore", "team": "Mumbai Mavericks", "runs": 58, "balls": 40,
                              "fours": 6, "sixes": 2, "strikeRate": 145.0, "out": True, "wickets": 0,
                              "bowlRuns": 0, "bowlOvers": "0.0", "economy": 0.0, "batted": True, "bowled": False},
            "Sanjay Iyer": {"name": "Sanjay Iyer", "team": "Chennai Chargers", "runs": 41, "balls": 27,
                            "fours": 4, "sixes": 1, "strikeRate": 151.85, "out": False, "wickets": 0,
                            "bowlRuns": 0, "bowlOvers": "0.0", "economy": 0.0, "batted": True, "bowled": False},
            "Karan Pillai": {"name": "Karan Pillai", "team": "Mumbai Mavericks", "runs": 0, "balls": 0,
                             "fours": 0, "sixes": 0, "strikeRate": 0.0, "out": False, "wickets": 3,
                             "bowlRuns": 22, "bowlOvers": "3.3", "economy": 6.29, "batted": False, "bowled": True},
        },
        "topScorers": [
            {"name": "Arjun Rathore", "team": "Mumbai Mavericks", "runs": 58, "balls": 40, "fours": 6,
             "sixes": 2, "strikeRate": 145.0, "out": True},
            {"name": "Sanjay Iyer", "team": "Chennai Chargers", "runs": 41, "balls": 27, "fours": 4,
             "sixes": 1, "strikeRate": 151.85, "out": False},
        ],
        "topWicketTakers": [
            {"name": "Karan Pillai", "team": "Mumbai Mavericks", "wickets": 3, "runs": 22, "overs": "3.3",
             "economy": 6.29},
        ],
        "recentBalls": [
            {"seq": 99, "overLabel": "8.2", "summary": "1 run by Sanjay Iyer off Karan Pillai"},
            {"seq": 100, "overLabel": "8.3", "summary": "4 runs by Sanjay Iyer off Karan Pillai"},
        ],
        "lastWicket": {"batter": "Karthik Menon", "wicketType": "bowled", "bowler": "Karan Pillai",
                       "overLabel": "8.1", "team": "Chennai Chargers", "score": 91, "wicket": 4},
        "predictions": [
            {"rank": 1, "name": "Asha", "points": 23, "exact": 2, "close": 1},
        ],
        "lastInningsSummary": {"innings": 1, "text": "Mumbai Mavericks finished on 160/7 in 20.0 overs.",
                               "highlights": ["a", "b", "c"]},
    }


class ScoringTests(unittest.TestCase):
    def test_buckets(self):
        self.assertEqual(stats.bucket_for_runs(0), 0)
        self.assertEqual(stats.bucket_for_runs(5), 0)
        self.assertEqual(stats.bucket_for_runs(6), 1)
        self.assertEqual(stats.bucket_for_runs(10), 1)
        self.assertEqual(stats.bucket_for_runs(11), 2)
        self.assertEqual(stats.bucket_for_runs(30), 2)

    def test_points(self):
        self.assertEqual(stats.bucket_points(1, 1), 10)
        self.assertEqual(stats.bucket_points(0, 1), 3)
        self.assertEqual(stats.bucket_points(2, 1), 3)
        self.assertEqual(stats.bucket_points(0, 2), 0)
        self.assertEqual(stats.bucket_points(2, 0), 0)

    def test_overs_only_legal_balls(self):
        self.assertEqual(stats.overs_text(0), "0.0")
        self.assertEqual(stats.overs_text(6), "1.0")
        self.assertEqual(stats.overs_text(75), "12.3")


class GroundingTests(unittest.TestCase):
    def test_commentary_fallback_uses_only_ball_data(self):
        ball = {"seq": 17, "overLabel": "4.2", "batter": "Arjun Rathore", "bowler": "Suresh Warrier",
                "runs": 6, "batRuns": 6, "extras": 0, "extraType": None, "wicket": False,
                "wicketType": None, "dismissed": None}
        line = ai.commentary_fallback(ball)
        self.assertIn("Arjun Rathore", line)
        self.assertIn("Suresh Warrier", line)
        self.assertTrue(ai.numbers_grounded(line, ai.extract_numbers(ball)))

    def test_commentary_fallback_wicket(self):
        ball = {"seq": 5, "overLabel": "1.5", "batter": "Vikram Sen", "bowler": "Suresh Warrier",
                "runs": 0, "batRuns": 0, "extras": 0, "extraType": None, "wicket": True,
                "wicketType": "bowled", "dismissed": "Vikram Sen"}
        line = ai.commentary_fallback(ball)
        self.assertTrue(line.startswith("Wicket!"))
        self.assertIn("Vikram Sen", line)
        self.assertTrue(ai.numbers_grounded(line, ai.extract_numbers(ball)))

    def test_number_guardrail_rejects_invented_stats(self):
        allowed = ai.extract_numbers({"runs": 41, "balls": 27, "overs": "8.3"})
        self.assertTrue(ai.numbers_grounded("Sanjay Iyer has 41 runs off 27 balls.", allowed))
        self.assertFalse(ai.numbers_grounded("Sanjay Iyer has 99 runs off 27 balls.", allowed))
        self.assertFalse(ai.numbers_grounded("The run rate is 12.75.", allowed))

    def test_moderation_blocks_abuse_and_threats(self):
        for bad in ["you are a fucking idiot", "chutiya fan", "I will kill you after the match", "go die"]:
            ok, reason = ai.moderate_rules(bad)
            self.assertFalse(ok, bad)
            self.assertTrue(reason)
        for good in ["What a six! Mumbai are on fire", "Great catch by the fielder", "Wicket! Let's go"]:
            ok, _ = ai.moderate_rules(good)
            self.assertTrue(ok, good)

    def test_summary_fallback_has_three_highlights(self):
        facts = sample_facts()
        text, highlights = ai.summary_fallback(
            "Mumbai Mavericks", 160, 7, "20.0",
            {"name": "Arjun Rathore", "runs": 58, "balls": 40, "fours": 6, "sixes": 2},
            {"name": "Karan Pillai", "wickets": 3, "runs": 22, "overs": "3.3"},
            14, 6, 9, 8.0,
        )
        self.assertIn("160/7", text)
        self.assertEqual(len(highlights), 3)
        allowed = ai.extract_numbers({"runs": 160, "wickets": 7, "overs": "20.0", "rr": 8.0, "b": 58,
                                      "balls": 40, "fours": 6, "sixes": 2, "w": 3, "r": 22, "bo": "3.3",
                                      "f": 14, "s": 6, "e": 9})
        for line in highlights:
            self.assertTrue(ai.numbers_grounded(line, allowed), line)


class AskTests(unittest.TestCase):
    def setUp(self):
        self.facts = sample_facts()

    def ask(self, q):
        return ai.deterministic_answer(q, self.facts)

    def test_top_scorer(self):
        ans = self.ask("Who is the top scorer?")
        self.assertIn("Arjun Rathore", ans)
        self.assertIn("58", ans)

    def test_top_wicket_taker(self):
        ans = self.ask("Who has taken the most wickets?")
        self.assertIn("Karan Pillai", ans)
        self.assertIn("3", ans)

    def test_chase_math(self):
        ans = self.ask("How many runs are needed to win?")
        self.assertIn("65", ans)
        self.assertIn("69", ans)
        ans = self.ask("What is the required run rate?")
        self.assertIn("5.65", ans)

    def test_player_question(self):
        ans = self.ask("How many runs did Arjun Rathore score?")
        self.assertIn("58", ans)
        ans = self.ask("What is Karan Pillai's economy?")
        self.assertIn("6.29", ans)

    def test_score_and_venue(self):
        self.assertIn("96/4", self.ask("What is the score?"))
        self.assertIn("Wankhede", self.ask("Where is the match being played?"))

    def test_unknown_question_is_not_answered(self):
        self.assertIsNone(self.ask("Who won the 2011 World Cup final?"))
        self.assertIsNone(self.ask("What is the weather in Delhi?"))

    def test_refusal_when_llm_off(self):
        import asyncio
        os.environ.pop("LLM_API_KEY", None)
        os.environ.pop("OPENROUTER_API_KEY", None)
        os.environ.pop("GROQ_API_KEY", None)
        os.environ.pop("GEMINI_API_KEY", None)
        os.environ.pop("GOOGLE_API_KEY", None)
        result = asyncio.run(ai.answer_question("Who won the 2011 World Cup final?", self.facts))
        self.assertEqual(result["answer"], ai.REFUSAL)


class FanoutTests(unittest.TestCase):
    def test_redis_bus_fans_out_across_instances(self):
        """G1: two hubs with a shared Redis bus deliver each other's events."""
        import asyncio
        import types
        from hub import Hub

        subscribers = []

        class FakePubSub:
            def __init__(self):
                self.queue = asyncio.Queue()

            async def subscribe(self, channel):
                subscribers.append(self.queue)

            async def listen(self):
                while True:
                    data = await self.queue.get()
                    yield {"type": "message", "data": data}

            async def close(self):
                pass

        class FakeRedis:
            def __init__(self, url):
                self.url = url

            @classmethod
            def from_url(cls, url, decode_responses=True):
                return cls(url)

            async def ping(self):
                return True

            def pubsub(self):
                return FakePubSub()

            async def publish(self, channel, data):
                for queue in list(subscribers):
                    queue.put_nowait(data)
                return len(subscribers)

            async def aclose(self):
                pass

        fake_redis = types.ModuleType("redis")
        fake_asyncio = types.SimpleNamespace(from_url=FakeRedis.from_url)
        fake_redis.asyncio = fake_asyncio
        saved = {name: sys.modules.get(name) for name in ("redis", "redis.asyncio")}
        sys.modules["redis"] = fake_redis
        sys.modules["redis.asyncio"] = fake_asyncio
        old_url = os.environ.get("REDIS_URL")
        os.environ["REDIS_URL"] = "redis://fake:6379/0"

        async def run():
            hub_a, hub_b = Hub(), Hub()
            await hub_a.start()
            await hub_b.start()
            try:
                self.assertIsNotNone(hub_a.bus)
                self.assertIsNotNone(hub_b.bus)
                queue_b = hub_b.subscribe("demo")
                await hub_a.publish("demo", {"type": "ball", "seq": 7})
                got = await asyncio.wait_for(queue_b.get(), timeout=1.0)
                self.assertEqual(got, {"type": "ball", "seq": 7})
                queue_a = hub_a.subscribe("demo")
                await hub_b.publish("demo", {"type": "ball", "seq": 8})
                got = await asyncio.wait_for(queue_a.get(), timeout=1.0)
                self.assertEqual(got, {"type": "ball", "seq": 8})
            finally:
                await hub_a.stop()
                await hub_b.stop()

        try:
            asyncio.run(run())
        finally:
            if old_url is None:
                os.environ.pop("REDIS_URL", None)
            else:
                os.environ["REDIS_URL"] = old_url
            for name, module in saved.items():
                if module is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = module


if __name__ == "__main__":
    unittest.main()
