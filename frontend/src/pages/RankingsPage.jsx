import { useEffect, useState } from "react";
import { api } from "../api";

const CATS = [
  { key: "batting", label: "Batting" },
  { key: "bowling", label: "Bowling" },
  { key: "allrounder", label: "All Rounder" },
  { key: "teams", label: "Teams" },
];

const FORMAT_LABELS = { test: "TEST", odi: "ODI", t20: "T20" };

function initials(name) {
  return String(name || "?")
    .split(" ")
    .map((p) => p[0])
    .slice(0, 2)
    .join("")
    .toUpperCase();
}

function Trend({ trend }) {
  if (trend === "up") {
    return (
      <span className="rank-arrow up" title="Moved up" aria-label="Moved up">
        ▲
      </span>
    );
  }
  if (trend === "down") {
    return (
      <span className="rank-arrow down" title="Moved down" aria-label="Moved down">
        ▼
      </span>
    );
  }
  return (
    <span className="rank-arrow same" title="No change" aria-label="No change">
      –
    </span>
  );
}

export default function RankingsPage() {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [gender, setGender] = useState("men");
  const [cat, setCat] = useState("batting");
  const [fmt, setFmt] = useState("test");

  useEffect(() => {
    let active = true;
    api("/api/rankings", { auth: false })
      .then((d) => {
        if (active) setData(d);
      })
      .catch((e) => {
        if (active) setError(e.message || "Could not load rankings.");
      });
    return () => {
      active = false;
    };
  }, []);

  const formats = data?.formats?.[gender] || (gender === "men" ? ["test", "odi", "t20"] : ["odi", "t20"]);
  const currentFmt = formats.includes(fmt) ? fmt : formats[0];
  const rows = data?.boards?.[gender]?.[currentFmt]?.[cat] || [];

  const pickGender = (g) => {
    setGender(g);
    const list = data?.formats?.[g] || (g === "men" ? ["test", "odi", "t20"] : ["odi", "t20"]);
    if (!list.includes(fmt)) setFmt(list[0]);
  };

  return (
    <div className="page">
      <section className="rank-hero">
        <p className="rank-hero-eyebrow">ICC Rankings</p>
        <h2 className="rank-hero-title">ICC {gender === "men" ? "men's" : "women's"} Cricket Rankings</h2>
        <div className="rank-hero-tabs" role="tablist" aria-label="Ranking category">
          {CATS.map((c) => (
            <button
              key={c.key}
              type="button"
              role="tab"
              aria-selected={cat === c.key}
              className={`rank-tab ${cat === c.key ? "active" : ""}`}
              onClick={() => setCat(c.key)}
            >
              {c.label}
            </button>
          ))}
        </div>
      </section>

      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}

      <div className="rank-controls">
        <div className="rank-formats" role="group" aria-label="Match format">
          {formats.map((f) => (
            <button
              key={f}
              type="button"
              className={`rank-fmt ${currentFmt === f ? "active" : ""}`}
              onClick={() => setFmt(f)}
              aria-pressed={currentFmt === f}
            >
              {FORMAT_LABELS[f] || f.toUpperCase()}
            </button>
          ))}
        </div>
        <div className="rank-gender" role="group" aria-label="Team category">
          {["men", "women"].map((g) => (
            <button
              key={g}
              type="button"
              className={`rank-gender-btn ${gender === g ? "active" : ""}`}
              onClick={() => pickGender(g)}
              aria-pressed={gender === g}
            >
              {g === "men" ? "Men" : "Women"}
            </button>
          ))}
        </div>
      </div>

      {data === null && !error ? (
        <div className="card skeleton" aria-busy="true">
          <div className="sk-line" />
          <div className="sk-line" />
          <div className="sk-line short" />
        </div>
      ) : rows.length === 0 ? (
        <div className="empty">
          <span className="empty-icon" aria-hidden="true">
            🏆
          </span>
          <p>No ranking rows for this choice.</p>
        </div>
      ) : (
        <div className="rank-card">
          <div className="rank-row rank-head-row" aria-hidden="true">
            <span className="rank-pos">Rank</span>
            <span className="rank-trend" />
            <span className="rank-who">{cat === "teams" ? "Team" : "Player"}</span>
            <span className="rank-pts">Points</span>
          </div>
          <ol className="rank-list">
            {rows.map((r) => (
              <li className="rank-row" key={`${r.rank}-${r.name}`}>
                <span className="rank-pos">{r.rank}</span>
                <span className="rank-trend">
                  <Trend trend={r.trend} />
                </span>
                <span className="rank-who">
                  <span className="player-avatar rank-avatar" aria-hidden="true">
                    {initials(r.name)}
                  </span>
                  <span className="rank-text">
                    <strong className="rank-name">{r.name}</strong>
                    <span className="rank-country">{r.country}</span>
                  </span>
                </span>
                <span className="rank-pts">{r.points}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      <p className="muted small">
        Sample ranking tables in the ICC style. Points are demo values, not live official numbers.
      </p>
    </div>
  );
}
