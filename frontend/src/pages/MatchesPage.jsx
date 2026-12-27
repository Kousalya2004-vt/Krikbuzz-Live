import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import { formatWhen } from "../format";

const TABS = [
  { key: "live", label: "Live" },
  { key: "recent", label: "Recent" },
  { key: "upcoming", label: "Upcoming" },
];

function statusKey(m) {
  return m.status === "completed" ? "recent" : m.status;
}

function RemindButton({ match, hasReminder, user, onToggleReminder }) {
  const onClick = () => {
    if (!user) {
      onToggleReminder(match.id);
      return;
    }
    onToggleReminder(match.id);
  };
  return (
    <button
      type="button"
      className={`btn ghost small-btn remind-btn ${hasReminder ? "active" : ""}`}
      onClick={onClick}
      aria-pressed={hasReminder}
      title={hasReminder ? "Reminder on. Tap to remove." : "Remind me before this match"}
    >
      {hasReminder ? "🔔 Reminder on" : "🔔 Remind me"}
    </button>
  );
}

function MatchCard({ match, user, hasReminder, onToggleReminder }) {
  const sc = match.scorecard || {};
  const live = match.status === "live";
  const completed = match.status === "completed";
  const upcoming = match.status === "upcoming";
  const teams = [
    { name: match.teams?.a?.name, short: match.teams?.a?.short, score: match.teamAScore },
    { name: match.teams?.b?.name, short: match.teams?.b?.short, score: match.teamBScore },
  ];

  return (
    <article className={`match-card ${match.status}`}>
      <header className="mc-series">
        <span>{match.series || match.name}</span>
        <span className="mc-type">{match.matchType}</span>
      </header>
      <p className="mc-sub">
        {match.matchType} • {match.venue}
      </p>

      <div className="mc-teams">
        {teams.map((t) => {
          let score = t.score || "";
          if (live) {
            if (sc.battingTeam === t.name) score = `${sc.runs}/${sc.wickets} (${sc.overs})`;
            else if (sc.target != null) score = `${sc.target - 1}`;
            else score = "Yet to bat";
          }
          return (
            <div className="mc-team" key={t.name}>
              <span className="team-badge" aria-hidden="true">
                {t.short}
              </span>
              <span className="team-name">{t.name}</span>
              <span className="mc-score">{score || "—"}</span>
            </div>
          );
        })}
      </div>

      {live && (
        <div className="mc-foot">
          <p className="mc-status live">
            <span className="live-dot" aria-hidden="true" /> Live now · {sc.battingTeam}{" "}
            {sc.runs}/{sc.wickets} after {sc.overs} overs
          </p>
          <a className="btn primary small-btn" href="#/match/demo">
            Watch live
          </a>
        </div>
      )}

      {completed && <p className="mc-status done">{match.result || "Match completed"}</p>}

      {upcoming && (
        <div className="mc-foot">
          <p className="mc-status upcoming">🕒 {formatWhen(match.startTime)}</p>
          <RemindButton match={match} hasReminder={hasReminder} user={user} onToggleReminder={onToggleReminder} />
        </div>
      )}
    </article>
  );
}

export default function MatchesPage({ initialTab = "live", user, reminders, onToggleReminder }) {
  const [matches, setMatches] = useState(null);
  const [error, setError] = useState("");
  const [tab, setTab] = useState(TABS.some((t) => t.key === initialTab) ? initialTab : "live");

  useEffect(() => {
    if (TABS.some((t) => t.key === initialTab)) setTab(initialTab);
  }, [initialTab]);

  const load = useCallback(async () => {
    try {
      const data = await api("/api/matches", { auth: false });
      setMatches(Array.isArray(data) ? data : []);
      setError("");
    } catch (e) {
      setError(e.message || "Could not load matches.");
    }
  }, []);

  useEffect(() => {
    load();
    const iv = setInterval(load, 60000);
    return () => clearInterval(iv);
  }, [load]);

  const counts = {};
  for (const key of TABS.map((t) => t.key)) counts[key] = 0;
  for (const m of matches || []) counts[statusKey(m)] = (counts[statusKey(m)] || 0) + 1;

  const shown = (matches || []).filter((m) => statusKey(m) === tab);
  const reminderSet = reminders || new Set();

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <p className="sb-eyebrow">Matches</p>
          <h2 className="page-title">Live Cricket Score</h2>
        </div>
        <button type="button" className="btn ghost small-btn" onClick={load}>
          Refresh
        </button>
      </div>

      <div className="tabbar" role="tablist" aria-label="Match lists">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            role="tab"
            aria-selected={tab === t.key}
            className={`tab ${tab === t.key ? "active" : ""}`}
            onClick={() => setTab(t.key)}
          >
            {t.label}
            {counts[t.key] ? <span className="tab-count">{counts[t.key]}</span> : null}
          </button>
        ))}
      </div>

      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}

      {matches === null && !error ? (
        <div className="card skeleton" aria-busy="true">
          <div className="sk-line" />
          <div className="sk-line" />
          <div className="sk-line short" />
        </div>
      ) : shown.length === 0 ? (
        <div className="empty">
          <span className="empty-icon" aria-hidden="true">
            🏏
          </span>
          <p>No {tab === "recent" ? "recent" : tab} matches right now.</p>
        </div>
      ) : (
        <div className="match-list">
          {shown.map((m) => (
            <MatchCard
              key={m.id}
              match={m}
              user={user}
              hasReminder={reminderSet.has(m.id)}
              onToggleReminder={onToggleReminder}
            />
          ))}
        </div>
      )}
    </div>
  );
}
