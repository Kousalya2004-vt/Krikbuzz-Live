import { useCallback, useEffect, useRef, useState } from "react";
import { api, wsUrl } from "./api";

const cacheKey = (id) => `kb_cache_${id}`;

function contextFromScorecard(sc, loop) {
  const legalBalls = sc?.legalBalls ?? 0;
  const nextOver = Math.min(19, Math.floor(legalBalls / 6) + (legalBalls % 6 ? 1 : 0));
  return {
    loop,
    innings: sc?.innings ?? 1,
    nextOver,
    currentOver: Math.min(19, Math.floor(legalBalls / 6)),
    inProgress: legalBalls % 6 !== 0,
    legalBalls,
  };
}

function readCache(id) {
  try {
    const raw = localStorage.getItem(cacheKey(id));
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

function writeCache(id, data) {
  try {
    localStorage.setItem(cacheKey(id), JSON.stringify(data));
  } catch {
    /* storage full or unavailable */
  }
}

/**
 * Loads the match, keeps the live feed over WebSocket, fills gaps over REST,
 * and reconnects from the last seen seq so no ball is missed.
 */
export function useLiveMatch(matchId) {
  const [match, setMatch] = useState(null);
  const [balls, setBalls] = useState([]);
  const [chats, setChats] = useState([]);
  const [status, setStatus] = useState("connecting"); // connecting | live | reconnecting | offline
  const [error, setError] = useState(null);
  const [overTick, setOverTick] = useState(0);
  const [summary, setSummary] = useState(null);
  const [cached, setCached] = useState(false);

  const lastSeqRef = useRef(0);
  const loopRef = useRef(null);
  const wsRef = useRef(null);
  const retryRef = useRef(0);
  const timersRef = useRef(new Set());
  const closedRef = useRef(false);
  const connectRef = useRef(null);

  const addTimer = useCallback((fn, ms) => {
    const timer = setTimeout(() => {
      timersRef.current.delete(timer);
      fn();
    }, ms);
    timersRef.current.add(timer);
    return timer;
  }, []);

  const applyBall = useCallback((ev) => {
    if (!ev || ev.type !== "ball") return;
    if (loopRef.current !== null && ev.loop !== undefined && ev.loop !== loopRef.current) {
      loopRef.current = ev.loop;
      lastSeqRef.current = ev.seq;
      setBalls([ev]);
    } else {
      if (ev.seq <= lastSeqRef.current) return;
      lastSeqRef.current = ev.seq;
      setBalls((prev) => [...prev.slice(-149), ev]);
    }
    setMatch((prev) => {
      if (!prev) return prev;
      const ctx = contextFromScorecard(ev.scorecard, ev.loop ?? prev.loop);
      return {
        ...prev,
        lastSeq: Math.max(prev.lastSeq || 0, ev.seq),
        loop: ev.loop ?? prev.loop,
        innings: ctx.innings,
        nextOver: ctx.nextOver,
        overInProgress: ctx.inProgress,
        scorecard: ev.scorecard,
        predictionContext: ctx,
      };
    });
  }, []);

  const handleBall = useCallback(
    async (ev) => {
      // If a live ball arrives with a gap, backfill from REST first.
      if (ev.seq > lastSeqRef.current + 1 && lastSeqRef.current > 0) {
        try {
          const data = await api(`/api/matches/${matchId}/balls?since=${lastSeqRef.current}`);
          for (const b of data.balls || []) {
            if (b.seq >= ev.seq) break;
            applyBall(b);
          }
        } catch {
          /* the next reconnect replay will recover missed balls */
        }
      }
      applyBall(ev);
    },
    [applyBall, matchId]
  );

  const refreshMeta = useCallback(async () => {
    try {
      const data = await api(`/api/matches/${matchId}`);
      loopRef.current = data.loop;
      setMatch(data);
      setSummary((data.summaries || []).slice(-1)[0] || null);
      return data;
    } catch {
      return null;
    }
  }, [matchId]);

  const onReset = useCallback(
    (msg) => {
      loopRef.current = msg.loop;
      setBalls([]);
      setSummary(null);
      setMatch((prev) =>
        prev
          ? {
              ...prev,
              loop: msg.loop,
              innings: 1,
              scorecard: msg.scorecard || prev.scorecard,
              predictionContext: contextFromScorecard(msg.scorecard, msg.loop),
              lastSeq: Math.max(prev.lastSeq || 0, lastSeqRef.current),
            }
          : prev
      );
      refreshMeta();
    },
    [refreshMeta]
  );

  const connect = useCallback(() => {
    if (closedRef.current) return;
    try {
      if (wsRef.current) {
        wsRef.current.onclose = null;
        wsRef.current.close();
      }
    } catch {
      /* ignore */
    }
    const ws = new WebSocket(wsUrl(matchId, lastSeqRef.current));
    wsRef.current = ws;

    ws.onopen = () => {
      retryRef.current = 0;
      setStatus("live");
      setError(null);
      setCached(false);
    };

    ws.onmessage = (e) => {
      let msg;
      try {
        msg = JSON.parse(e.data);
      } catch {
        return;
      }
      switch (msg.type) {
        case "ball":
          handleBall(msg);
          break;
        case "commentary":
          setBalls((prev) =>
            prev.map((b) => (b.seq === msg.seq ? { ...b, commentary: msg.text, commentarySource: "llm" } : b))
          );
          break;
        case "chat":
          if (msg.message) {
            setChats((prev) => (prev.some((m) => m.id === msg.message.id) ? prev : [...prev.slice(-99), msg.message]));
          }
          break;
        case "predictions_scored":
          setOverTick((t) => t + 1);
          break;
        case "innings_summary":
          setSummary({ innings: msg.innings, text: msg.text, highlights: msg.highlights || [], source: msg.source });
          break;
        case "match_reset":
          onReset(msg);
          break;
        case "error":
          setError(msg.message || "Live connection error");
          break;
        default:
          break;
      }
    };

    ws.onclose = () => {
      if (wsRef.current !== ws || closedRef.current) return;
      setStatus("reconnecting");
      const delay = Math.min(500 * 2 ** retryRef.current, 5000);
      retryRef.current += 1;
      addTimer(() => {
        if (connectRef.current) connectRef.current();
      }, delay);
    };

    ws.onerror = () => {
      try {
        ws.close();
      } catch {
        /* ignore */
      }
    };
  }, [addTimer, handleBall, matchId, onReset]);

  useEffect(() => {
    connectRef.current = connect;
  }, [connect]);

  useEffect(() => {
    closedRef.current = false;
    let stopped = false;
    const timers = timersRef.current;

    const boot = async () => {
      if (stopped) return;
      setStatus("connecting");
      try {
        const data = await api(`/api/matches/${matchId}`);
        if (stopped) return;
        loopRef.current = data.loop;
        lastSeqRef.current = data.lastSeq;
        setMatch(data);
        setBalls(data.recentBalls || []);
        setSummary((data.summaries || []).slice(-1)[0] || null);
        setError(null);
        setCached(false);
        api(`/api/matches/${matchId}/chat`)
          .then((d) => {
            if (!stopped) setChats(d.messages || []);
          })
          .catch(() => {});
        connect();
      } catch (err) {
        if (stopped) return;
        const cache = readCache(matchId);
        if (cache && cache.match) {
          setCached(true);
          setMatch(cache.match);
          setBalls(cache.balls || []);
          setStatus("offline");
        } else {
          setError(err.message || "Could not load the match.");
          setStatus("offline");
        }
        addTimer(boot, 3000);
      }
    };

    const onOnline = () => {
      if (wsRef.current && wsRef.current.readyState === 1) return;
      boot();
    };

    boot();
    window.addEventListener("online", onOnline);

    return () => {
      stopped = true;
      closedRef.current = true;
      window.removeEventListener("online", onOnline);
      timers.forEach(clearTimeout);
      timers.clear();
      try {
        if (wsRef.current) {
          wsRef.current.onclose = null;
          wsRef.current.close();
        }
      } catch {
        /* ignore */
      }
    };
  }, [addTimer, connect, matchId]);

  // Keep a local snapshot so the scorecard still shows when offline (PWA).
  useEffect(() => {
    if (match && !cached) {
      writeCache(matchId, { match, balls: balls.slice(-40), savedAt: Date.now() });
    }
  }, [match, balls, matchId, cached]);

  return { match, balls, chats, status, error, overTick, summary, cached, refreshMeta };
}
