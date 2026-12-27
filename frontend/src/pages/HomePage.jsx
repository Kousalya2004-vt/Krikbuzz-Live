import { useEffect, useState } from "react";
import { api } from "../api";
import { formatWhen } from "../format";

export default function HomePage() {
  const [matches, setMatches] = useState(null);

  useEffect(() => {
    let active = true;
    api("/api/matches", { auth: false })
      .then((d) => {
        if (active) setMatches(Array.isArray(d) ? d : []);
      })
      .catch(() => {
        if (active) setMatches([]);
      });
    return () => {
      active = false;
    };
  }, []);

  const live = (matches || []).find((m) => m.status === "live");
  const upcoming = (matches || []).find((m) => m.status === "upcoming");
  const recent = (matches || []).find((m) => m.status === "completed");
  const sc = live?.scorecard || {};

  return (
    <div className="page">
      <section className="home-hero">
        <p className="sb-eyebrow">Krikbuzz Live</p>
        <h2 className="home-title">Scores, squads and reminders in one place</h2>
        <p className="muted">
          Follow the live match centre. Check live, recent and upcoming matches. Browse all players. Set a reminder
          for the next match so you do not miss the start.
        </p>
        <div className="home-cta">
          <a className="btn primary" href="#/match/demo">
            Open live match centre
          </a>
          <a className="btn secondary" href="#/matches">
            See all matches
          </a>
        </div>
      </section>

      <div className="home-grid">
        <a className="home-card" href="#/matches/live">
          <span className="home-icon" aria-hidden="true">
            🔴
          </span>
          <strong>Live matches</strong>
          {live ? (
            <>
              <p className="muted small">{live.name}</p>
              <p className="home-score">
                {sc.battingShort} {sc.runs}/{sc.wickets} ({sc.overs})
              </p>
            </>
          ) : (
            <p className="muted small">No live match now.</p>
          )}
        </a>

        <a className="home-card" href="#/matches/upcoming">
          <span className="home-icon" aria-hidden="true">
            🕒
          </span>
          <strong>Upcoming matches</strong>
          {upcoming ? (
            <>
              <p className="muted small">{upcoming.name}</p>
              <p className="home-when">{formatWhen(upcoming.startTime)}</p>
            </>
          ) : (
            <p className="muted small">No upcoming match.</p>
          )}
        </a>

        <a className="home-card" href="#/matches/recent">
          <span className="home-icon" aria-hidden="true">
            ✅
          </span>
          <strong>Recent results</strong>
          {recent ? (
            <>
              <p className="muted small">{recent.name}</p>
              <p className="home-when">{recent.result}</p>
            </>
          ) : (
            <p className="muted small">No recent match.</p>
          )}
        </a>

        <a className="home-card" href="#/players">
          <span className="home-icon" aria-hidden="true">
            🧑‍🎤
          </span>
          <strong>All players</strong>
          <p className="muted small">Squads of four teams with roles and match stats.</p>
        </a>

        <a className="home-card" href="#/reminders">
          <span className="home-icon" aria-hidden="true">
            🔔
          </span>
          <strong>Reminders</strong>
          <p className="muted small">Pick a match. Get an alert before it starts.</p>
        </a>
      </div>
    </div>
  );
}
