"""AI layer for Krikbuzz Live.

Every AI feature has a deterministic, data-grounded fallback so the product
works without an API key. When an LLM is configured (Groq, OpenRouter, Gemini
or any OpenAI-compatible endpoint) it only rephrases facts supplied in JSON.
All LLM output is validated: any number that is not present in the facts is
rejected and the grounded fallback is used instead.
"""
from __future__ import annotations

import asyncio
import json
import os
import re

import httpx

# ---------------------------------------------------------------------------
# LLM configuration
# ---------------------------------------------------------------------------

def _env(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def llm_config() -> dict | None:
    provider = _env("LLM_PROVIDER").lower()
    key = (
        _env("LLM_API_KEY")
        or _env("OPENROUTER_API_KEY")
        or _env("GROQ_API_KEY")
        or _env("GEMINI_API_KEY")
        or _env("GOOGLE_API_KEY")
    )
    if not key:
        return None
    if not provider:
        if _env("OPENROUTER_API_KEY"):
            provider = "openrouter"
        elif _env("GROQ_API_KEY"):
            provider = "groq"
        elif _env("GEMINI_API_KEY") or _env("GOOGLE_API_KEY"):
            provider = "gemini"
        else:
            provider = "openai"
    model = _env("LLM_MODEL")
    if not model:
        model = {
            "groq": "llama-3.1-8b-instant",
            "openrouter": "google/gemma-2-9b-it:free",
            "gemini": "gemini-2.0-flash",
        }.get(provider, "gpt-4o-mini")
    return {"provider": provider, "key": key, "model": model, "base_url": _env("LLM_BASE_URL")}


def llm_enabled() -> bool:
    return llm_config() is not None


async def llm_complete(
    system: str,
    user: str,
    max_tokens: int = 120,
    temperature: float = 0.4,
    timeout: float = 8.0,
) -> str | None:
    """Call the configured LLM. Returns None on any failure (never raises)."""
    cfg = llm_config()
    if not cfg:
        return None
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if cfg["provider"] == "gemini":
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{cfg['model']}:generateContent"
                resp = await client.post(
                    url,
                    params={"key": cfg["key"]},
                    json={
                        "systemInstruction": {"parts": [{"text": system}]},
                        "contents": [{"role": "user", "parts": [{"text": user}]}],
                        "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
                    },
                )
                resp.raise_for_status()
                data = resp.json()
                parts = data["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in parts).strip()
            base = cfg["base_url"] or {
                "groq": "https://api.groq.com/openai/v1",
                "openrouter": "https://openrouter.ai/api/v1",
            }.get(cfg["provider"], "https://api.openai.com/v1")
            headers = {"Authorization": f"Bearer {cfg['key']}", "Content-Type": "application/json"}
            if cfg["provider"] == "openrouter":
                headers["HTTP-Referer"] = "https://krikbuzz.live"
                headers["X-Title"] = "Krikbuzz Live"
            resp = await client.post(
                f"{base.rstrip('/')}/chat/completions",
                headers=headers,
                json={
                    "model": cfg["model"],
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
            )
            resp.raise_for_status()
            return (resp.json()["choices"][0]["message"]["content"] or "").strip()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Number-grounding guardrail
# ---------------------------------------------------------------------------

NUM_RE = re.compile(r"\d+(?:\.\d+)?")


def extract_numbers(value) -> set[float]:
    nums: set[float] = set()
    if isinstance(value, bool):
        return nums
    if isinstance(value, (int, float)):
        nums.add(float(value))
        return nums
    if isinstance(value, str):
        for match in NUM_RE.findall(value):
            try:
                nums.add(float(match))
            except ValueError:
                pass
        for whole, frac in re.findall(r"(\d+)\.(\d+)", value):
            try:
                nums.add(float(whole))
                nums.add(float(frac))
            except ValueError:
                pass
        return nums
    if isinstance(value, dict):
        for v in value.values():
            nums |= extract_numbers(v)
        return nums
    if isinstance(value, (list, tuple, set)):
        for v in value:
            nums |= extract_numbers(v)
        return nums
    return nums


def numbers_grounded(text: str, allowed: set[float]) -> bool:
    """True only if every number in text appears in the allowed facts."""
    for match in NUM_RE.findall(text):
        try:
            if float(match) not in allowed:
                return False
        except ValueError:
            return False
    return True


# ---------------------------------------------------------------------------
# Ball commentary
# ---------------------------------------------------------------------------

def commentary_fallback(b: dict) -> str:
    """One line built only from the ball's own fields."""
    batter = b.get("batter") or "the batter"
    bowler = b.get("bowler") or "the bowler"
    label = b.get("overLabel") or ""
    v = int(b.get("seq", 0)) % 3
    if b.get("wicket"):
        wtype = b.get("wicketType") or "out"
        dismissed = b.get("dismissed") or batter
        if wtype == "run out":
            return f"Wicket! {dismissed} is run out at {label}."
        verb = {
            "bowled": "is bowled by",
            "caught": "is caught off",
            "lbw": "is trapped lbw by",
            "stumped": "is stumped off",
        }.get(wtype, "is out to")
        return f"Wicket! {dismissed} {verb} {bowler} at {label}."
    extra = b.get("extraType")
    if extra == "wide":
        return f"Wide at {label}. {bowler} strays down the leg side."
    if extra == "noball":
        return f"No ball at {label}! {bowler} oversteps."
    if extra in ("bye", "legbye"):
        kind = "Byes" if extra == "bye" else "Leg byes"
        return f"{kind}, {b.get('extras', 0)} run. {bowler} beats {batter} at {label}."
    runs = int(b.get("runs", 0))
    if runs == 6:
        return (
            f"Six at {label}! {batter} launches {bowler} over the ropes."
            if v else f"Maximum! {batter} clears the fence off {bowler}, six runs."
        )
    if runs == 4:
        return (
            f"Four at {label}! {batter} pierces the gap off {bowler}."
            if v else f"Boundary! {batter} drives {bowler} to the rope for four."
        )
    if runs == 0:
        return (
            f"Dot ball at {label}. {bowler} keeps {batter} quiet."
            if v else f"Tight line from {bowler}, {batter} can only block at {label}."
        )
    if runs == 1:
        return (
            f"Single at {label}. {batter} works {bowler} away for one."
            if v else f"One run. {batter} nudges {bowler} into the gap."
        )
    return f"{runs} runs at {label}. {batter} places {bowler} into the gap."


def _clean_line(text: str) -> str | None:
    if not text:
        return None
    text = " ".join(text.replace('"', "").replace("'", "").split())
    text = re.sub(r"^\s*(commentary|comment|line)\s*[:\-]\s*", "", text, flags=re.I)
    if not text or len(text) > 180:
        return None
    if "\n" in text:
        return None
    if len(text.split()) > 26:
        return None
    return text


async def commentary_llm(ball: dict) -> str | None:
    """Ask the LLM for one commentary line, validated against ball data only."""
    if not llm_enabled():
        return None
    facts = {
        "overLabel": ball.get("overLabel"),
        "batter": ball.get("batter"),
        "bowler": ball.get("bowler"),
        "runs": ball.get("runs"),
        "batRuns": ball.get("batRuns"),
        "extras": ball.get("extras"),
        "extraType": ball.get("extraType"),
        "wicket": bool(ball.get("wicket")),
        "wicketType": ball.get("wicketType"),
        "dismissed": ball.get("dismissed"),
    }
    system = (
        "You are a cricket commentator. Write ONE line of live commentary for the ball "
        "described in the JSON. Use ONLY facts from the JSON. Never add numbers, player "
        "names, team names or statistics that are not in the JSON. Maximum 18 words, one sentence."
    )
    try:
        raw = await asyncio.wait_for(
            llm_complete(system, json.dumps(facts), max_tokens=60, temperature=0.7, timeout=7.0),
            timeout=8.0,
        )
    except Exception:
        raw = None
    line = _clean_line(raw or "")
    if not line:
        return None
    if not numbers_grounded(line, extract_numbers(facts)):
        return None
    return line


# ---------------------------------------------------------------------------
# Innings summary (G2)
# ---------------------------------------------------------------------------

def summary_fallback(
    team: str, runs: int, wickets: int, overs: str, top_batter: dict | None,
    top_bowler: dict | None, fours: int, sixes: int, extras: int, run_rate: float,
) -> tuple[str, list[str]]:
    highlights: list[str] = []
    if top_batter and top_batter.get("balls", 0) > 0:
        highlights.append(
            f"{top_batter['name']} top-scored with {top_batter['runs']} runs off "
            f"{top_batter['balls']} balls ({top_batter['fours']} fours, {top_batter['sixes']} sixes)."
        )
    if top_bowler and top_bowler.get("wickets", 0) > 0:
        plural = "s" if top_bowler["wickets"] != 1 else ""
        highlights.append(
            f"{top_bowler['name']} took {top_bowler['wickets']} wicket{plural} for "
            f"{top_bowler['runs']} runs in {top_bowler['overs']} overs."
        )
    highlights.append(
        f"{team} hit {fours} fours and {sixes} sixes and scored at {run_rate} runs per over."
    )
    while len(highlights) < 3:
        highlights.append(f"{team} scored {extras} extras in the innings.")
    text = f"{team} finished on {runs}/{wickets} in {overs} overs at {run_rate} runs per over."
    return text, highlights[:3]


async def summary_llm(facts: dict) -> tuple[str, list[str]] | None:
    if not llm_enabled():
        return None
    system = (
        "You write a short cricket innings summary from FACTS JSON only. Never invent numbers "
        "or names. Copy numbers exactly. Reply with strict JSON only: "
        '{"summary": "two short sentences", "highlights": ["...", "...", "..."]} with exactly 3 highlights.'
    )
    try:
        raw = await asyncio.wait_for(
            llm_complete(system, json.dumps(facts), max_tokens=260, temperature=0.3, timeout=8.0),
            timeout=9.0,
        )
    except Exception:
        raw = None
    if not raw:
        return None
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", raw)
    try:
        data = json.loads(raw)
        text = _clean_line(str(data.get("summary", "")))
        highlights = [
            _clean_line(str(h)) for h in data.get("highlights", []) if str(h).strip()
        ]
    except Exception:
        return None
    if not text or len(highlights) < 3:
        return None
    if len(highlights) > 3:
        highlights = highlights[:3]
    allowed = extract_numbers(facts)
    if not numbers_grounded(text, allowed):
        return None
    for h in highlights:
        if not h or not numbers_grounded(h, allowed):
            return None
    return text, highlights


# ---------------------------------------------------------------------------
# Chat moderation (M5)
# ---------------------------------------------------------------------------

_ABUSE_WORDS = [
    "fuck", "fucking", "fucker", "motherfucker", "shit", "shitty", "bitch", "bastard",
    "asshole", "dickhead", "cunt", "whore", "slut", "wanker", "retard", "retarded",
    "nigger", "nigga", "faggot", "fag", "rape", "raping", "madarchod", "bhosdi",
    "bhosdike", "bhosda", "chutiya", "chutia", "chutiye", "gandu", "gaandu", "bhenchod",
    "behenchod", "bhenchood", "lund", "lauda", "randi", "randwa", "harami", "kutta",
    "kamina", "kamine", "jhatu", "tharki", "rape", "muthal",
]
_ABUSE_RE = re.compile(r"\b(" + "|".join(sorted(set(_ABUSE_WORDS), key=len, reverse=True)) + r")(?:s|es|er|ers|ing|ed)?\b", re.I)
_THREAT_PATTERNS = [
    re.compile(p, re.I)
    for p in (
        r"\b(i|we|they)\s*(will|am going to|gonna|want to|am gonna)\s*(kill|hurt|stab|shoot|beat)\s*(you|him|her|them|u)\b",
        r"\bkill\s+(yourself|urself|himself|herself)\b",
        r"\bgo\s+die\b",
        r"\b(u|you|your)\s+(are|r)\s+(dead|finished)\b",
        r"\bfind\s+you\s+and\b",
    )
]
_LEET = str.maketrans({"@": "a", "0": "o", "1": "i", "3": "e", "4": "a", "5": "s", "$": "s", "!": "i"})


def moderate_rules(text: str) -> tuple[bool, str]:
    lowered = text.lower()
    deleet = lowered.translate(_LEET)
    for pat in _THREAT_PATTERNS:
        if pat.search(lowered) or pat.search(deleet):
            return False, "threat or harassment"
    for candidate in (lowered, deleet):
        match = _ABUSE_RE.search(candidate)
        if match:
            return False, "abusive language"
    return True, ""


async def moderate_text(text: str) -> tuple[bool, str]:
    """Rule-based filter first (fast, offline); optional LLM second opinion."""
    ok, reason = moderate_rules(text)
    if not ok:
        return False, reason
    if not llm_enabled():
        return True, ""
    system = (
        "You are a strict chat moderator for a cricket fan chat. Decide if the message is abuse, "
        "hate, sexual harassment, or a threat. Cricket banter and criticism of players are allowed. "
        'Reply with JSON only: {"verdict":"ok"} or {"verdict":"abuse","reason":"short reason"}.'
    )
    try:
        raw = await asyncio.wait_for(
            llm_complete(system, text[:500], max_tokens=60, temperature=0.0, timeout=3.0),
            timeout=4.0,
        )
    except Exception:
        raw = None
    if raw:
        match = re.search(r"\{.*\}", raw, re.S)
        if match:
            try:
                data = json.loads(match.group(0))
                if str(data.get("verdict", "")).lower() == "abuse":
                    return False, str(data.get("reason") or "abusive language")[:80]
            except Exception:
                pass
    return True, ""


# ---------------------------------------------------------------------------
# Ask the match (M6b)
# ---------------------------------------------------------------------------

REFUSAL = (
    "I can only answer questions from this match's stored data (score, players, overs, "
    "predictions). I don't have the data to answer that."
)


def _has(ql: str, *phrases: str) -> bool:
    return any(p in ql for p in phrases)


def deterministic_answer(question: str, facts: dict) -> str | None:
    ql = re.sub(r"[^a-z0-9+\-\s]", " ", question.lower())
    ql = " ".join(ql.split())
    if not ql:
        return None
    words = set(ql.split())
    sc = facts["score"]

    # Player-specific questions
    player = None
    for names in facts.get("squads", {}).values():
        for name in names:
            parts = name.lower().split()
            last = parts[-1]
            if name.lower() in ql or (len(last) > 3 and last in words):
                player = facts.get("players", {}).get(name)
                break
        if player:
            break
    if player:
        p = player
        name = p["name"]
        if _has(ql, "strike rate"):
            if p["batted"]:
                return (
                    f"{name} has a strike rate of {p['strikeRate']} in this match "
                    f"({p['runs']} runs off {p['balls']} balls)."
                )
            return f"{name} has not batted yet in this match."
        bowl_intent = _has(ql, "wicket", "bowl", "economy", "figures")
        bat_intent = _has(ql, "how many runs", "runs", "score", "scored", "batting", "bat", "six", "four")
        if bowl_intent and not bat_intent:
            if p["bowled"]:
                plural = "s" if p["wickets"] != 1 else ""
                return (
                    f"{name} has taken {p['wickets']} wicket{plural} for {p['bowlRuns']} runs "
                    f"in {p['bowlOvers']} overs (economy {p['economy']})."
                )
            return f"{name} has not bowled in this match."
        if bat_intent:
            if p["batted"]:
                return (
                    f"{name} has scored {p['runs']} runs off {p['balls']} balls in this match "
                    f"(strike rate {p['strikeRate']}, {p['fours']} fours, {p['sixes']} sixes)."
                )
            if p["bowled"]:
                plural = "s" if p["wickets"] != 1 else ""
                return (
                    f"{name} has not batted yet. With the ball: {p['wickets']} wicket{plural} "
                    f"for {p['bowlRuns']} runs in {p['bowlOvers']} overs."
                )
            return f"{name} has not batted or bowled yet in this match."
        bits = []
        if p["batted"]:
            bits.append(f"scored {p['runs']} runs off {p['balls']} balls (strike rate {p['strikeRate']})")
        if p["bowled"]:
            plural = "s" if p["wickets"] != 1 else ""
            bits.append(f"taken {p['wickets']} wicket{plural} for {p['bowlRuns']} runs in {p['bowlOvers']} overs")
        if bits:
            return f"{name} has " + " and ".join(bits) + " in this match."
        return f"{name} has not batted or bowled yet in this match."

    # Predictions
    if _has(ql, "leaderboard", "predictor", "predictions", "top fan", "most points", "prediction leader"):
        preds = facts.get("predictions") or []
        if not preds:
            return "No fan has scored prediction points yet in this match."
        top = preds[0]
        return (
            f"{top['name']} leads the prediction leaderboard with {top['points']} points "
            f"({top['exact']} exact and {top['close']} close picks)."
        )

    # Venue / teams
    if _has(ql, "venue", "stadium", "where is the match", "where is this match"):
        return f"This match is played at {facts['match']['venue']}."
    if _has(ql, "who is playing", "which teams", "teams", "who plays"):
        return f"{facts['teams']['a']} are playing {facts['teams']['b']} at {facts['match']['venue']}."

    # Summaries
    if _has(ql, "innings summary"):
        last = facts.get("lastInningsSummary")
        if last:
            return last["text"]
        return "No innings has finished yet in this match."
    if _has(ql, "summary", "highlights", "what happened", "match update", "how is the match going"):
        parts = [
            f"{inn['team']} {inn['runs']}/{inn['wickets']} in {inn['overs']} overs"
            for inn in facts["innings"]
        ]
        return "Innings so far: " + "; ".join(parts) + "."

    # Top scorer
    if _has(ql, "top scorer", "highest scorer", "most runs", "most run", "leading run", "top batter",
            "best batter", "orange cap", "highest run", "top run"):
        scorers = facts.get("topScorers") or []
        if not scorers:
            return "No runs have been scored yet in this match."
        t = scorers[0]
        status = "is out" if t["out"] else "is not out"
        return (
            f"{t['name']} ({t['team']}) is the top scorer with {t['runs']} runs off {t['balls']} balls "
            f"(strike rate {t['strikeRate']}) and {status}."
        )

    # Top wicket taker
    if _has(ql, "most wicket", "top wicket", "leading wicket", "best bowler", "top bowler", "purple cap",
            "highest wicket"):
        bowlers = facts.get("topWicketTakers") or []
        if not bowlers:
            return "No wickets have fallen yet in this match."
        t = bowlers[0]
        plural = "s" if t["wickets"] != 1 else ""
        return (
            f"{t['name']} ({t['team']}) leads the wicket-takers with {t['wickets']} wicket{plural} "
            f"for {t['runs']} runs in {t['overs']} overs (economy {t['economy']})."
        )

    # Boundaries
    fours_total = sum(i["fours"] for i in facts["innings"])
    sixes_total = sum(i["sixes"] for i in facts["innings"])
    if _has(ql, "boundar"):
        return (
            f"This match has {fours_total} fours and {sixes_total} sixes so far "
            f"({fours_total + sixes_total} boundaries in total)."
        )
    if _has(ql, "four"):
        return f"This match has {fours_total} fours so far."
    if _has(ql, "six"):
        return f"This match has {sixes_total} sixes so far."

    # Chase math
    if _has(ql, "required run rate", "run rate needed", "required rate", "rrr"):
        if sc.get("requiredRunRate") is None:
            return "There is no target yet. The first innings is still in progress."
        return (
            f"{sc['battingTeam']} need {sc['runsNeeded']} runs from {sc['ballsRemaining']} balls. "
            f"The required run rate is {sc['requiredRunRate']}."
        )
    if _has(ql, "runs needed", "how many runs do", "need to win", "to win", "target", "chase",
            "who is winning", "who will win", "who wins", "ahead", "winning"):
        if sc.get("target") is None:
            return (
                f"Innings 1 is in progress: {sc['battingTeam']} are {sc['runs']}/{sc['wickets']} "
                f"after {sc['overs']} overs at a run rate of {sc['runRate']}. No target is set yet."
            )
        return (
            f"{sc['battingTeam']} need {sc['runsNeeded']} runs from {sc['ballsRemaining']} balls to beat "
            f"{sc['bowlingTeam']}'s {sc['target'] - 1}. Required run rate is {sc['requiredRunRate']}; "
            f"current run rate is {sc['runRate']}."
        )

    # Run rate
    if _has(ql, "run rate", "scoring rate", "crr"):
        return f"The current run rate for {sc['battingTeam']} is {sc['runRate']} after {sc['overs']} overs."

    # Overs remaining
    if _has(ql, "overs left", "balls left", "balls remaining", "overs remaining", "how many overs"):
        br = int(sc["ballsRemaining"])
        return f"{br} balls remain ({br // 6} overs and {br % 6} balls) in this innings."

    # Bowler / batters
    if _has(ql, "who is bowling", "who bowls", "bowler"):
        b = sc["bowler"]
        plural = "s" if b["wickets"] != 1 else ""
        return (
            f"{b['name']} is bowling. Figures: {b['wickets']} wicket{plural} for {b['runs']} runs "
            f"in {b['overs']} overs."
        )
    if _has(ql, "who is batting", "who is on strike", "on strike", "at the crease", "striker",
            "who is in", "non striker", "nonstriker"):
        s, ns = sc["striker"], sc["nonStriker"]
        return (
            f"{s['name']} is on strike with {s['runs']} runs off {s['balls']} balls. "
            f"{ns['name']} is at the other end with {ns['runs']} runs off {ns['balls']} balls."
        )

    # Partnership
    if _has(ql, "partnership"):
        p = sc.get("partnership") or {"runs": 0, "balls": 0}
        return f"The current partnership is {p['runs']} runs from {p['balls']} balls for {sc['battingTeam']}."

    # Last wicket
    if _has(ql, "last wicket", "who got out", "who was out", "last dismissal", "when did"):
        lw = facts.get("lastWicket")
        if not lw:
            return "No wicket has fallen yet in this match."
        return (
            f"The last wicket was {lw['batter']} ({lw['wicketType']}), dismissed by {lw['bowler']} "
            f"at {lw['overLabel']}. {lw['team']} were {lw['score']}/{lw['wicket']}."
        )

    # Recent balls
    if _has(ql, "last ball", "last over", "recent ball", "recent deliveries"):
        recent = facts.get("recentBalls") or []
        if not recent:
            return "No balls have been bowled yet in this match."
        if "over" in ql:
            current_over = recent[-1]["overLabel"].split(".")[0]
            this_over = [b for b in recent if b["overLabel"].split(".")[0] == current_over]
            return "This over: " + ", ".join(b["summary"] for b in this_over) + "."
        return f"Last ball ({recent[-1]['overLabel']}): {recent[-1]['summary']}"

    # Innings
    if _has(ql, "which innings", "what innings", "innings"):
        return (
            f"The match is in innings {sc['innings']}, with {sc['battingTeam']} batting on "
            f"{sc['runs']}/{sc['wickets']} after {sc['overs']} overs."
        )

    # Score
    if _has(ql, "score", "total", "how many runs", "wickets", "batting"):
        text = (
            f"{sc['battingTeam']} are {sc['runs']}/{sc['wickets']} after {sc['overs']} overs against "
            f"{sc['bowlingTeam']} (run rate {sc['runRate']})."
        )
        if sc.get("target") is not None:
            text += (
                f" They need {sc['runsNeeded']} runs from {sc['ballsRemaining']} balls to win "
                f"(required run rate {sc['requiredRunRate']})."
            )
        return text

    return None


async def answer_question(question: str, facts: dict) -> dict:
    """Answer from stored facts. Returns {answer, source}."""
    direct = deterministic_answer(question, facts)
    if direct:
        return {"answer": direct, "source": "data"}
    if not llm_enabled():
        return {"answer": REFUSAL, "source": "guardrail"}
    system = (
        "You answer questions about a live cricket match using ONLY the FACTS JSON. "
        "Never invent numbers, players, teams or events; copy numbers exactly from FACTS. "
        "If FACTS do not contain the answer, reply exactly NOT_IN_DATA. "
        "Answer in at most 2 short sentences."
    )
    user = f"FACTS:\n{json.dumps(facts, separators=(',', ':'), default=str)}\n\nQUESTION: {question}"
    try:
        raw = await asyncio.wait_for(
            llm_complete(system, user, max_tokens=160, temperature=0.1, timeout=8.0),
            timeout=9.0,
        )
    except Exception:
        raw = None
    if not raw:
        return {"answer": REFUSAL, "source": "guardrail"}
    if "NOT_IN_DATA" in raw.upper():
        return {"answer": REFUSAL, "source": "guardrail"}
    text = " ".join(raw.split())
    if len(text) > 420:
        text = text[:420]
    if not numbers_grounded(text, extract_numbers(facts)):
        return {"answer": REFUSAL, "source": "guardrail"}
    return {"answer": text, "source": "llm"}
