import { useCallback, useEffect, useRef, useState } from "react";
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
  const [wicketAlert, setWicketAlert] = useState(null);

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

  // Wicket alerts: always show a banner in the page, and also a browser
  // notification when the browser allows it.
  useEffect(() => {
    const latest = balls[balls.length - 1];
    if (!latest || latest.seq === notifiedSeq.current) return;
    notifiedSeq.current = latest.seq;
    if (!latest.wicket || !alertsOn) return;
    setWicketAlert({ seq: latest.seq, text: latest.commentary });
    if (typeof Notification !== "undefined" && Notification.permission === "granted") {
      try {
        new Notification("Wicket! 🏏", {
          body: latest.commentary,
          tag: `kb-wicket-${latest.seq}`,
          icon: "/favicon.svg",
        });
      } catch {
        /* some browsers need a service worker for notifications */
      }
    }
  }, [balls, alertsOn]);

  // Hide the wicket banner after a few seconds.
  useEffect(() => {
    if (!wicketAlert) return;
    const t = setTimeout(() => setWicketAlert(null), 8000);
    return () => clearTimeout(t);
  }, [wicketAlert]);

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
      {wicketAlert && (
        <div className="notice error wicket-alert" role="alert">
          <span>🏏 Wicket! {wicketAlert.text}</span>
          <button type="button" className="link-btn" onClick={() => setWicketAlert(null)}>
            Close
          </button>
        </div>
      )}
      <div className="col-main">
        <Scoreboard match={match} balls={balls} status={status} cached={cached} />
        <LivePanel balls={balls} summary={summary} status={status} error={error} onRetry={retry} />
      </div>

      <aside className="col-side" aria-label="Predictions, ask the match, fan chat and leaderboard">
        <PredictPanel
          matchId={matchId}
          match={match}
          user={user}
          onLogin={() => openAuth("login")}
          overTick={overTick}
        />
        <AskPanel matchId={matchId} />
        <ChatPanel matchId={matchId} user={user} chats={chats} onLogin={() => openAuth("login")} />
        <LeadersPanel matchId={matchId} user={user} overTick={overTick} loop={match?.loop} />
      </aside>
    </div>
  );
}
