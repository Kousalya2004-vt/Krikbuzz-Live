import { useCallback, useEffect, useRef, useState } from "react";
import { api, getToken, setToken } from "./api";
import { useLiveMatch } from "./useLiveMatch";
import Scoreboard from "./components/Scoreboard";
import LivePanel from "./components/LivePanel";
import PredictPanel from "./components/PredictPanel";
import ChatPanel from "./components/ChatPanel";
import AskPanel from "./components/AskPanel";
import LeadersPanel from "./components/LeadersPanel";
import AuthModal from "./components/AuthModal";
import "./App.css";

const MATCH_ID = "demo";
const TABS = [
  { id: "live", label: "Live", icon: "🏏" },
  { id: "predict", label: "Predict", icon: "🎯" },
  { id: "chat", label: "Chat", icon: "💬" },
  { id: "ask", label: "Ask", icon: "🤖" },
  { id: "leaders", label: "Leaders", icon: "🏆" },
];

function loadUser() {
  try {
    if (!getToken()) return null;
    return JSON.parse(localStorage.getItem("kb_user") || "null");
  } catch {
    return null;
  }
}

function saveUser(user) {
  try {
    if (user) localStorage.setItem("kb_user", JSON.stringify(user));
    else localStorage.removeItem("kb_user");
  } catch {
    /* ignore */
  }
}

export default function App() {
  const [user, setUser] = useState(loadUser);
  const [authOpen, setAuthOpen] = useState(false);
  const [tab, setTab] = useState("live");
  const [alertsOn, setAlertsOn] = useState(() => {
    try {
      return localStorage.getItem("kb_alerts") === "1";
    } catch {
      return false;
    }
  });
  const { match, balls, chats, status, error, overTick, summary, cached, refreshMeta } = useLiveMatch(MATCH_ID);
  const tabRefs = useRef({});
  const notifiedSeq = useRef(0);

  // Validate a stored session on load.
  useEffect(() => {
    if (!getToken()) return;
    api("/api/auth/me")
      .then((d) => {
        setUser(d.user);
        saveUser(d.user);
      })
      .catch((e) => {
        if (e.status === 401) {
          setToken("");
          saveUser(null);
          setUser(null);
        }
      });
  }, []);

  const logout = () => {
    setToken("");
    saveUser(null);
    setUser(null);
  };

  const onAuth = (token, nextUser) => {
    setToken(token);
    saveUser(nextUser);
    setUser(nextUser);
    setAuthOpen(false);
  };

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

  const enableAlerts = async () => {
    if (typeof Notification === "undefined") return;
    let perm = Notification.permission;
    if (perm !== "granted") {
      try {
        perm = await Notification.requestPermission();
      } catch {
        perm = "denied";
      }
    }
    const on = perm === "granted";
    setAlertsOn(on);
    try {
      localStorage.setItem("kb_alerts", on ? "1" : "0");
    } catch {
      /* ignore */
    }
  };

  const onTabKeyDown = (e, idx) => {
    if (!["ArrowRight", "ArrowLeft", "Home", "End"].includes(e.key)) return;
    e.preventDefault();
    let next = idx;
    if (e.key === "ArrowRight") next = (idx + 1) % TABS.length;
    if (e.key === "ArrowLeft") next = (idx - 1 + TABS.length) % TABS.length;
    if (e.key === "Home") next = 0;
    if (e.key === "End") next = TABS.length - 1;
    setTab(TABS[next].id);
    tabRefs.current[TABS[next].id]?.focus();
  };

  const retry = useCallback(() => {
    refreshMeta();
    window.location.reload();
  }, [refreshMeta]);

  const alertsSupported = typeof Notification !== "undefined";

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to match content
      </a>

      <header className="topbar">
        <div className="topbar-inner">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              🏏
            </span>
            <div>
              <h1 className="brand-name">Krikbuzz Live</h1>
              <p className="brand-sub">Live cricket match centre</p>
            </div>
          </div>

          <div className="topbar-actions">
            {alertsSupported && (
              <button
                type="button"
                className={`btn ghost small-btn ${alertsOn ? "active" : ""}`}
                onClick={enableAlerts}
                aria-pressed={alertsOn}
                title="Get a push notification when a wicket falls"
              >
                🔔 <span className="hide-xs">{alertsOn ? "Wicket alerts on" : "Wicket alerts"}</span>
              </button>
            )}
            {user ? (
              <div className="user-chip">
                <span className="user-name">{user.name}</span>
                {user.role === "admin" && <span className="role-badge">admin</span>}
                <button type="button" className="btn ghost small-btn" onClick={logout}>
                  Log out
                </button>
              </div>
            ) : (
              <button type="button" className="btn primary small-btn" onClick={() => setAuthOpen(true)}>
                Log in
              </button>
            )}
          </div>
        </div>
      </header>

      <main id="main" className="container">
        {!match && error ? (
          <div className="card error-card" role="alert">
            <h2>We could not load the match</h2>
            <p>{error}</p>
            <button type="button" className="btn primary" onClick={retry}>
              Try again
            </button>
          </div>
        ) : (
          <>
            <Scoreboard match={match} balls={balls} status={status} cached={cached} />

            <nav className="tabs" role="tablist" aria-label="Match sections">
              {TABS.map((t, idx) => (
                <button
                  key={t.id}
                  ref={(el) => {
                    tabRefs.current[t.id] = el;
                  }}
                  id={`tab-${t.id}`}
                  type="button"
                  role="tab"
                  aria-selected={tab === t.id}
                  aria-controls={`panel-${t.id}`}
                  tabIndex={tab === t.id ? 0 : -1}
                  className={`tab ${tab === t.id ? "active" : ""}`}
                  onClick={() => setTab(t.id)}
                  onKeyDown={(e) => onTabKeyDown(e, idx)}
                >
                  <span aria-hidden="true">{t.icon}</span> {t.label}
                </button>
              ))}
            </nav>

            <div
              id={`panel-${tab}`}
              className="tabpanel"
              role="tabpanel"
              aria-labelledby={`tab-${tab}`}
              tabIndex={0}
            >
              {tab === "live" && (
                <LivePanel balls={balls} summary={summary} status={status} error={error} onRetry={retry} />
              )}
              {tab === "predict" && (
                <PredictPanel matchId={MATCH_ID} match={match} user={user} onLogin={() => setAuthOpen(true)} overTick={overTick} />
              )}
              {tab === "chat" && (
                <ChatPanel matchId={MATCH_ID} user={user} chats={chats} onLogin={() => setAuthOpen(true)} />
              )}
              {tab === "ask" && <AskPanel matchId={MATCH_ID} />}
              {tab === "leaders" && (
                <LeadersPanel matchId={MATCH_ID} user={user} overTick={overTick} loop={match?.loop} />
              )}
            </div>
          </>
        )}
      </main>

      <footer className="footer">
        <p>
          Demo match <code>demo</code> loops forever · one ball every few seconds · AI is grounded in stored ball
          data
        </p>
      </footer>

      {authOpen && <AuthModal onClose={() => setAuthOpen(false)} onAuth={onAuth} />}
    </div>
  );
}
