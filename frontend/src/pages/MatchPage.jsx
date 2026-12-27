import { useCallback, useEffect, useRef } from "react";
import { api, getToken, setToken } from "../api";
import { useLiveMatch } from "../useLiveMatch";
import Scoreboard from "../components/Scoreboard";
import LivePanel from "../components/LivePanel";
import PredictPanel from "../components/PredictPanel";
import ChatPanel from "../components/ChatPanel";
import AskPanel from "../components/AskPanel";
import LeadersPanel from "../components/LeadersPanel";

function saveUser(user) {
  try {
    if (user) localStorage.setItem("kb_user", JSON.stringify(user));
    else localStorage.removeItem("kb_user");
  } catch {
    /* ignore */
  }
}

export default function MatchPage({ matchId, user, alertsOn, openAuth, refreshUser }) {
  const { match, balls, chats, status, error, overTick, summary, cached, refreshMeta } = useLiveMatch(matchId);
  const notifiedSeq = useRef(0);

  // Validate a stored session on load.
  useEffect(() => {
    if (!getToken()) return;
    api("/api/auth/me")
      .then((d) => {
        saveUser(d.user);
        refreshUser(d.user);
      })
      .catch((e) => {
        if (e.status === 401) {
          setToken("");
          saveUser(null);
          refreshUser(null);
        }
      });
  }, [refreshUser]);

  // Push notification for wickets (bonus).
  useEffect(() => {
    const latest = balls[balls.length - 1];
    if (!latest || latest.seq === notifiedSeq.current) return;
    notifiedSeq.current = latest.seq;
    if (!latest.wicket || !alertsOn) return;
    if (typeof Notification === "undefined" || Notification.permission !== "granted") return;
    try {
      new Notification("Wicket! 🏏", {
        body: latest.commentary,
        tag: `kb-wicket-${latest.seq}`,
        icon: "/favicon.svg",
      });
    } catch {
      /* some browsers need a service worker for notifications */
    }
  }, [balls, alertsOn]);

  const retry = useCallback(() => {
    refreshMeta();
    window.location.reload();
  }, [refreshMeta]);

  if (!match && error) {
    return (
      <div className="card error-card" role="alert">
        <h2>We could not load the match</h2>
        <p>{error}</p>
        <button type="button" className="btn primary" onClick={retry}>
          Try again
        </button>
      </div>
    );
  }

  return (
    <div className="layout">
      <div className="col-main">
        <Scoreboard match={match} balls={balls} status={status} cached={cached} />
        <LivePanel balls={balls} summary={summary} status={status} error={error} onRetry={retry} />
        <AskPanel matchId={matchId} />
      </div>

      <aside className="col-side" aria-label="Predictions, leaderboard and fan chat">
        <PredictPanel
          matchId={matchId}
          match={match}
          user={user}
          onLogin={() => openAuth("login")}
          overTick={overTick}
        />
        <LeadersPanel matchId={matchId} user={user} overTick={overTick} loop={match?.loop} />
        <ChatPanel matchId={matchId} user={user} chats={chats} onLogin={() => openAuth("login")} />
      </aside>
    </div>
  );
}
