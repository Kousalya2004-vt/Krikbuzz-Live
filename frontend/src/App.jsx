import { useCallback, useEffect, useState } from "react";
import { api, getToken, setToken } from "./api";
import { formatWhen } from "./format";
import AuthModal from "./components/AuthModal";
import HomePage from "./pages/HomePage";
import MatchesPage from "./pages/MatchesPage";
import PlayersPage from "./pages/PlayersPage";
import RankingsPage from "./pages/RankingsPage";
import RemindersPage from "./pages/RemindersPage";
import MatchPage from "./pages/MatchPage";
import "./App.css";

const NAV = [
  { href: "#/", label: "Home", match: (r) => r === "" },
  { href: "#/matches", label: "Matches", match: (r) => r === "matches" || r.startsWith("matches/") },
  { href: "#/players", label: "Players", match: (r) => r.startsWith("players") },
  { href: "#/rankings", label: "Rankings", match: (r) => r.startsWith("rankings") },
  { href: "#/reminders", label: "Reminders", match: (r) => r.startsWith("reminders") },
  { href: "#/match/demo", label: "Live now", match: (r) => r.startsWith("match/") },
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

function useHashRoute() {
  const read = () => window.location.hash.replace(/^#\/?/, "").replace(/\/+$/, "");
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const onChange = () => {
      setRoute(read());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);
  return route;
}

export default function App() {
  const route = useHashRoute();
  const [user, setUser] = useState(loadUser);
  const [authMode, setAuthMode] = useState(null);
  const [reminders, setReminders] = useState(() => new Set());
  const [dueReminders, setDueReminders] = useState([]);
  const [alertNote, setAlertNote] = useState(null);
  const [alertsOn, setAlertsOn] = useState(() => {
    try {
      return localStorage.getItem("kb_alerts") === "1";
    } catch {
      return false;
    }
  });

  // Load the user's reminders after login.
  useEffect(() => {
    if (!user) {
      setReminders(new Set());
      setDueReminders([]);
      return;
    }
    let active = true;
    api("/api/reminders")
      .then((d) => {
        if (active) setReminders(new Set((d.reminders || []).map((r) => r.matchId)));
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [user]);

  // Check reminders every 30 seconds. Alert when a match starts soon.
  useEffect(() => {
    if (!user) return;
    let stopped = false;
    const check = async () => {
      try {
        const d = await api("/api/reminders");
        if (stopped) return;
        let reminded = {};
        try {
          reminded = JSON.parse(localStorage.getItem("kb_reminded") || "{}");
        } catch {
          reminded = {};
        }
        const due = [];
        const now = Date.now();
        for (const r of d.reminders || []) {
          const m = r.match;
          const t = m?.startTime ? new Date(m.startTime).getTime() : NaN;
          if (Number.isNaN(t)) continue;
          const diff = t - now;
          if (diff <= 10 * 60 * 1000 && diff > -60 * 60 * 1000) {
            due.push(m);
            if (!reminded[m.id]) {
              reminded[m.id] = true;
              if (typeof Notification !== "undefined" && Notification.permission === "granted") {
                try {
                  new Notification("Match starts soon 🏏", {
                    body: `${m.name} — ${m.venue}`,
                    tag: `kb-reminder-${m.id}`,
                    icon: "/favicon.svg",
                  });
                } catch {
                  /* ignore */
                }
              }
            }
          }
        }
        try {
          localStorage.setItem("kb_reminded", JSON.stringify(reminded));
        } catch {
          /* ignore */
        }
        setDueReminders(due);
      } catch {
        /* offline or not logged in */
      }
    };
    check();
    const iv = setInterval(check, 30000);
    return () => {
      stopped = true;
      clearInterval(iv);
    };
  }, [user, reminders]);

  const logout = () => {
    setToken("");
    saveUser(null);
    setUser(null);
  };

  const onAuth = (token, nextUser) => {
    setToken(token);
    saveUser(nextUser);
    setUser(nextUser);
    setAuthMode(null);
  };

  const openAuth = (mode) => setAuthMode(mode);
  const closeAuth = useCallback(() => setAuthMode(null), []);

  const refreshUser = useCallback((nextUser) => {
    setUser(nextUser);
  }, []);

  const toggleReminder = useCallback(
    async (matchId) => {
      if (!user) {
        setAuthMode("login");
        return;
      }
      const has = reminders.has(matchId);
      try {
        if (has) {
          await api(`/api/reminders/${matchId}`, { method: "DELETE" });
          setReminders((prev) => {
            const next = new Set(prev);
            next.delete(matchId);
            return next;
          });
        } else {
          await api("/api/reminders", { method: "POST", body: { matchId } });
          setReminders((prev) => new Set(prev).add(matchId));
        }
      } catch (e) {
        if (e.status === 401) {
          logout();
          setAuthMode("login");
        }
      }
    },
    [reminders, user]
  );

  // Hide the alert message after a few seconds.
  useEffect(() => {
    if (!alertNote) return;
    const t = setTimeout(() => setAlertNote(null), 7000);
    return () => clearTimeout(t);
  }, [alertNote]);

  const enableAlerts = async () => {
    if (typeof Notification === "undefined") {
      setAlertNote({ text: "This browser does not support notifications.", tone: "warn" });
      return;
    }
    if (alertsOn) {
      setAlertsOn(false);
      try {
        localStorage.setItem("kb_alerts", "0");
      } catch {
        /* ignore */
      }
      setAlertNote({ text: "Alerts are off.", tone: "" });
      return;
    }
    let perm = Notification.permission;
    if (perm !== "granted") {
      try {
        perm = await Notification.requestPermission();
      } catch {
        perm = "denied";
      }
    }
    if (perm === "granted") {
      setAlertsOn(true);
      try {
        localStorage.setItem("kb_alerts", "1");
      } catch {
        /* ignore */
      }
      setAlertNote({ text: "Alerts are on. You will get wicket alerts and match reminders.", tone: "success" });
      try {
        new Notification("Alerts are on 🏏", {
          body: "You will get wicket alerts and match reminders.",
          icon: "/favicon.svg",
        });
      } catch {
        /* ignore */
      }
    } else if (perm === "denied") {
      // Browser notifications are blocked. Alerts still show inside the page.
      setAlertsOn(true);
      try {
        localStorage.setItem("kb_alerts", "1");
      } catch {
        /* ignore */
      }
      setAlertNote({
        text: "Page alerts are on. Wicket alerts and reminders show at the top of the page. Browser notifications are blocked in your browser settings.",
        tone: "" ,
      });
    } else {
      setAlertNote({ text: "You did not allow notifications. Click the bell again and choose Allow.", tone: "warn" });
    }
  };

  const alertsSupported = typeof Notification !== "undefined";

  // Simple page router from the URL hash.
  const segs = route.split("/").filter(Boolean);
  let page;
  if (segs[0] === "matches") {
    page = (
      <MatchesPage
        initialTab={segs[1] || "live"}
        user={user}
        reminders={reminders}
        onToggleReminder={toggleReminder}
      />
    );
  } else if (segs[0] === "players") {
    page = <PlayersPage />;
  } else if (segs[0] === "rankings") {
    page = <RankingsPage />;
  } else if (segs[0] === "reminders") {
    page = (
      <RemindersPage
        user={user}
        reminders={reminders}
        onToggleReminder={toggleReminder}
        openAuth={openAuth}
        alertsOn={alertsOn}
        enableAlerts={enableAlerts}
      />
    );
  } else if (segs[0] === "match" && segs[1]) {
    page = (
      <MatchPage
        matchId={segs[1]}
        user={user}
        alertsOn={alertsOn}
        openAuth={openAuth}
        refreshUser={refreshUser}
      />
    );
  } else {
    page = <HomePage />;
  }

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to page content
      </a>

      <header className="topbar">
        <div className="topbar-inner">
          <a className="brand" href="#/" aria-label="Krikbuzz home">
            <span className="brand-mark" aria-hidden="true">
              K
            </span>
            <div>
              <h1 className="brand-name">krikbuzz</h1>
              <p className="brand-sub">Live match centre</p>
            </div>
          </a>

          <div className="topbar-actions">
            <span className="ai-pill hide-xs">
              <span className="ai-dot" aria-hidden="true" />
              Instant AI
            </span>
            {alertsSupported && (
              <button
                type="button"
                className={`btn ghost bell-btn ${alertsOn ? "active" : ""}`}
                onClick={enableAlerts}
                aria-pressed={alertsOn}
                aria-label={alertsOn ? "Browser alerts on" : "Turn on browser alerts"}
                title="Get browser alerts for wickets and reminders"
              >
                🔔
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
              <>
                <button type="button" className="btn ghost small-btn" onClick={() => openAuth("login")}>
                  Log in
                </button>
                <button type="button" className="btn primary small-btn" onClick={() => openAuth("signup")}>
                  Sign up
                </button>
              </>
            )}
          </div>
        </div>

        <nav className="mainnav" aria-label="Main pages">
          {NAV.map((item) => (
            <a
              key={item.href}
              href={item.href}
              className={`nav-link ${item.match(route) ? "active" : ""}`}
              aria-current={item.match(route) ? "page" : undefined}
            >
              {item.label}
              {item.label === "Reminders" && reminders.size > 0 && (
                <span className="nav-badge">{reminders.size}</span>
              )}
            </a>
          ))}
        </nav>
      </header>

      <main id="main" className="container">
        {alertNote && (
          <div className={`notice ${alertNote.tone} alert-note`} role="status">
            <span>🔔 {alertNote.text}</span>
            <button type="button" className="link-btn" onClick={() => setAlertNote(null)}>
              Close
            </button>
          </div>
        )}
        {dueReminders.length > 0 && (
          <div className="notice warn reminder-banner" role="status">
            <span>
              🔔 Reminder: <strong>{dueReminders[0].name}</strong> starts soon (
              {formatWhen(dueReminders[0].startTime)}).
            </span>
            <span className="reminder-banner-actions">
              <a className="btn primary small-btn" href="#/matches/upcoming">
                View match
              </a>
              <button type="button" className="link-btn" onClick={() => setDueReminders([])}>
                Dismiss
              </button>
            </span>
          </div>
        )}
        {page}
      </main>

      <footer className="footer">
        <p>
          Demo match <code>demo</code> loops forever · one ball every few seconds · AI is grounded in stored ball
          data
        </p>
      </footer>

      {authMode && <AuthModal initialMode={authMode} onClose={closeAuth} onAuth={onAuth} />}
    </div>
  );
}
