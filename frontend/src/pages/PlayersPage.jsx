import { useEffect, useMemo, useState } from "react";
import { api } from "../api";

const ROLE_TITLES = {
  Wicketkeeper: "Wicket Keepers",
  Batter: "Batters",
  "All-rounder": "All-rounders",
  Bowler: "Bowlers",
};

function initials(name) {
  return String(name || "?")
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

function PlayerRow({ player }) {
  const stats = [];
  if (player.batted) {
    stats.push(`${player.runs} runs`);
    stats.push(`SR ${Number(player.strikeRate).toFixed(1)}`);
  }
  if (player.bowled) {
    stats.push(`${player.wickets} wkts`);
    stats.push(`Econ ${Number(player.economy).toFixed(2)}`);
  }
  return (
    <li className="player-row">
      <span className="player-avatar" aria-hidden="true">
        {initials(player.name)}
      </span>
      <div className="player-info">
        <div className="player-top">
          <strong className="player-name">{player.name}</strong>
          <span className="team-badge small" title={player.team}>
            {player.teamShort}
          </span>
        </div>
        <p className="player-role">{player.role}</p>
        <p className="player-bio">{player.bio}</p>
        {stats.length > 0 && (
          <div className="player-stats">
            {stats.map((s) => (
              <span className="stat-pill" key={s}>
                {s}
              </span>
            ))}
          </div>
        )}
      </div>
    </li>
  );
}

export default function PlayersPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [role, setRole] = useState("All");
  const [team, setTeam] = useState("All");

  useEffect(() => {
    let active = true;
    api("/api/players?matchId=demo", { auth: false })
      .then((d) => {
        if (active) setData(d);
      })
      .catch((e) => {
        if (active) setError(e.message || "Could not load players.");
      });
    return () => {
      active = false;
    };
  }, []);

  const allPlayers = useMemo(() => {
    if (!data) return [];
    const out = [];
    for (const t of data.teams || []) out.push(...(t.players || []));
    return out;
  }, [data]);

  const shown = allPlayers.filter(
    (p) => (role === "All" || p.role === role) && (team === "All" || p.team === team)
  );
  const roles = data?.roles || Object.keys(ROLE_TITLES);
  const teams = data?.teams || [];
  const shownRoles = role === "All" ? roles : roles.filter((r) => r === role);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <p className="sb-eyebrow">All Players</p>
          <h2 className="page-title">Squads and Player Stats</h2>
        </div>
        <span className="muted small">{allPlayers.length} players</span>
      </div>

      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}

      <div className="filter-bar" aria-label="Player filters">
        <div className="filter-group">
          <span className="filter-label">Role</span>
          <div className="chip-row">
            {["All", ...roles].map((r) => (
              <button
                key={r}
                type="button"
                className={`filter-chip ${role === r ? "active" : ""}`}
                onClick={() => setRole(r)}
                aria-pressed={role === r}
              >
                {r}
              </button>
            ))}
          </div>
        </div>
        <div className="filter-group">
          <span className="filter-label">Team</span>
          <div className="chip-row">
            <button
              type="button"
              className={`filter-chip ${team === "All" ? "active" : ""}`}
              onClick={() => setTeam("All")}
              aria-pressed={team === "All"}
            >
              All
            </button>
            {teams.map((t) => (
              <button
                key={t.name}
                type="button"
                className={`filter-chip ${team === t.name ? "active" : ""}`}
                onClick={() => setTeam(t.name)}
                aria-pressed={team === t.name}
              >
                {t.short}
              </button>
            ))}
          </div>
        </div>
        {(role !== "All" || team !== "All") && (
          <button
            type="button"
            className="link-btn reset-link"
            onClick={() => {
              setRole("All");
              setTeam("All");
            }}
          >
            Reset
          </button>
        )}
      </div>

      {data === null && !error ? (
        <div className="card skeleton" aria-busy="true">
          <div className="sk-line" />
          <div className="sk-line" />
          <div className="sk-line short" />
        </div>
      ) : shown.length === 0 ? (
        <div className="empty">
          <span className="empty-icon" aria-hidden="true">
            🧑‍🎤
          </span>
          <p>No players match these filters.</p>
        </div>
      ) : (
        shownRoles.map((r) => {
          const list = shown.filter((p) => p.role === r);
          if (!list.length) return null;
          return (
            <section className="player-section" key={r}>
              <h3 className="role-head">{ROLE_TITLES[r] || r}</h3>
              <ul className="player-list">
                {list.map((p) => (
                  <PlayerRow key={`${p.team}-${p.name}`} player={p} />
                ))}
              </ul>
            </section>
          );
        })
      )}
    </div>
  );
}
