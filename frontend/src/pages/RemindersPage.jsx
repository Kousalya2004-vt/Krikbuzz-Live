import { useEffect, useState } from "react";
import { api } from "../api";
import { formatWhen } from "../format";

export default function RemindersPage({ user, reminders, onToggleReminder, openAuth, alertsOn, enableAlerts }) {
  const [upcoming, setUpcoming] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    api("/api/matches?status=upcoming", { auth: false })
      .then((d) => {
        if (active) setUpcoming(Array.isArray(d) ? d : []);
      })
      .catch((e) => {
        if (active) setError(e.message || "Could not load upcoming matches.");
      });
    return () => {
      active = false;
    };
  }, []);

  const reminderSet = reminders || new Set();
  const mine = (upcoming || []).filter((m) => reminderSet.has(m.id));

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <p className="sb-eyebrow">Reminders</p>
          <h2 className="page-title">Match Reminders</h2>
        </div>
      </div>

      {!user ? (
        <div className="card gate-card">
          <h3>Log in to set reminders</h3>
          <p className="muted">Use your account. We will keep your reminders for the upcoming matches.</p>
          <button type="button" className="btn primary" onClick={() => openAuth("login")}>
            Log in
          </button>
        </div>
      ) : (
        <>
          <div className="card reminder-info">
            <div>
              <h3>How reminders work</h3>
              <p className="muted small">
                Pick an upcoming match below. When the match starts within 10 minutes, this page shows an alert.
                Turn on browser alerts to get a pop-up too.
              </p>
            </div>
            {typeof Notification !== "undefined" && (
              <button
                type="button"
                className={`btn ghost small-btn ${alertsOn ? "active" : ""}`}
                onClick={enableAlerts}
                aria-pressed={alertsOn}
              >
                {alertsOn ? "🔔 Browser alerts on" : "🔔 Turn on browser alerts"}
              </button>
            )}
          </div>

          {error && (
            <p className="notice error" role="alert">
              {error}
            </p>
          )}

          <section>
            <h3 className="role-head">Your reminders ({mine.length})</h3>
            {mine.length === 0 ? (
              <div className="empty">
                <span className="empty-icon" aria-hidden="true">
                  🔔
                </span>
                <p>No reminders yet.</p>
                <p className="muted small">Tap "Remind me" on an upcoming match below.</p>
              </div>
            ) : (
              <ul className="reminder-list">
                {mine.map((m) => (
                  <li key={m.id} className="reminder-row">
                    <div>
                      <strong>{m.name}</strong>
                      <p className="muted small">
                        {m.matchType} • {m.venue}
                      </p>
                      <p className="mc-status upcoming">🕒 {formatWhen(m.startTime)}</p>
                    </div>
                    <button
                      type="button"
                      className="btn ghost small-btn"
                      onClick={() => onToggleReminder(m.id)}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section>
            <h3 className="role-head">Upcoming matches</h3>
            {upcoming === null ? (
              <div className="card skeleton" aria-busy="true">
                <div className="sk-line" />
                <div className="sk-line short" />
              </div>
            ) : (
              <ul className="reminder-list">
                {upcoming.map((m) => {
                  const on = reminderSet.has(m.id);
                  return (
                    <li key={m.id} className={`reminder-row ${on ? "on" : ""}`}>
                      <div>
                        <strong>{m.name}</strong>
                        <p className="muted small">
                          {m.matchType} • {m.venue}
                        </p>
                        <p className="mc-status upcoming">🕒 {formatWhen(m.startTime)}</p>
                      </div>
                      <button
                        type="button"
                        className={`btn ${on ? "ghost" : "primary"} small-btn`}
                        onClick={() => onToggleReminder(m.id)}
                        aria-pressed={on}
                      >
                        {on ? "🔔 Reminder on" : "Remind me"}
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
