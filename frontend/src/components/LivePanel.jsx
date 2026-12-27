import { useState } from "react";

const FILTERS = [
  { id: "all", label: "All", test: () => true },
  { id: "wickets", label: "Wickets", test: (b) => b.wicket },
  { id: "boundaries", label: "Boundaries", test: (b) => !b.wicket && Number(b.runs) >= 4 && !b.extraType },
  { id: "extras", label: "Extras", test: (b) => Boolean(b.extraType) },
];

function ballLabel(ball) {
  if (ball.wicket) return "W";
  if (ball.extraType === "wide") return "wd";
  if (ball.extraType === "noball") return "nb";
  if (ball.extraType === "legbye") return "lb";
  return String(ball.runs);
}

function ballTone(ball) {
  if (ball.wicket) return "w";
  if (ball.runs >= 4) return "boundary";
  if (ball.extraType) return "extra";
  return "";
}

function ballDesc(ball) {
  if (ball.wicket) {
    return `Wicket! ${ball.dismissed || ball.batter}${ball.wicketType ? ` (${ball.wicketType})` : ""}`;
  }
  if (ball.extraType === "wide") return "Wide";
  if (ball.extraType === "noball") return "No ball";
  if (ball.extraType === "legbye") return "Leg bye";
  return `${ball.runs} run${ball.runs === 1 ? "" : "s"}`;
}

function BallItem({ ball, isNew }) {
  const tone = ballTone(ball);
  return (
    <li className={`feed-item ${tone} ${isNew ? "new" : ""}`}>
      <span className={`ball-badge ${tone}`} aria-hidden="true">
        {ballLabel(ball)}
      </span>
      <div className="feed-body">
        <div className="feed-meta">
          <span className="over-label">Over {ball.overLabel}</span>
          <span className={`feed-desc ${tone}`}>{ballDesc(ball)}</span>
          <span className="muted">
            {ball.batter} off {ball.bowler}
          </span>
        </div>
        <p className="commentary">{ball.commentary}</p>
      </div>
      <span className={`ai-tag ${ball.commentarySource === "llm" ? "llm" : ""}`}>
        {ball.commentarySource === "llm" ? "AI" : "Live"}
      </span>
    </li>
  );
}

export default function LivePanel({ balls, summary, status, error, onRetry }) {
  const [filter, setFilter] = useState("all");
  const feed = [...balls].reverse();
  const active = FILTERS.find((f) => f.id === filter) || FILTERS[0];

  // Group the full feed by over so each over header shows the real totals,
  // even when a filter hides some of its balls.
  const groups = [];
  for (const b of feed) {
    const over = b.over ?? 0;
    let g = groups.find((x) => x.over === over);
    if (!g) {
      g = { over, balls: [], runs: 0, wickets: 0 };
      groups.push(g);
    }
    g.balls.push(b);
    g.runs += Number(b.runs || 0);
    if (b.wicket) g.wickets += 1;
  }
  const visibleGroups = groups
    .map((g) => ({ ...g, balls: g.balls.filter(active.test) }))
    .filter((g) => g.balls.length > 0);

  return (
    <div className="panel-stack">
      {error && status !== "live" && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}

      {summary && (
        <article className="card summary-card">
          <div className="card-head">
            <h3>Innings {summary.innings} summary</h3>
            <span className={`ai-tag ${summary.source === "llm" ? "llm" : ""}`}>
              {summary.source === "llm" ? "AI" : "Auto"}
            </span>
          </div>
          <p>{summary.text}</p>
          <ul className="highlights">
            {(summary.highlights || []).map((h, i) => (
              <li key={i}>{h}</li>
            ))}
          </ul>
        </article>
      )}

      <div className="section-head">
        <h2>Ball-by-ball</h2>
        {balls.length > 0 && <span className="muted">Latest first</span>}
      </div>

      {balls.length > 0 && (
        <div className="feed-filters" role="group" aria-label="Filter ball feed">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              className={`filter-chip ${filter === f.id ? "active" : ""}`}
              aria-pressed={filter === f.id}
              onClick={() => setFilter(f.id)}
            >
              {f.label}
              <span className="filter-count">{balls.filter(f.test).length}</span>
            </button>
          ))}
        </div>
      )}

      {feed.length === 0 ? (
        <div className="empty">
          <span className="empty-icon" aria-hidden="true">
            🏏
          </span>
          <p>Waiting for the first ball of the innings…</p>
          <p className="muted">New balls appear here the moment they are bowled.</p>
          {error && (
            <button type="button" className="btn secondary" onClick={onRetry}>
              Try again
            </button>
          )}
        </div>
      ) : visibleGroups.length === 0 ? (
        <div className="empty">
          <p>No balls match this filter yet.</p>
          <button type="button" className="btn secondary" onClick={() => setFilter("all")}>
            Show all balls
          </button>
        </div>
      ) : (
        <ol className="feed feed-scroll" tabIndex={0} aria-label="Ball-by-ball feed, scroll for older balls">
          {visibleGroups.map((g) => (
            <li key={g.over} className="feed-over-group">
              <div className="over-sep">
                <span className="over-sep-name">Over {g.over + 1}</span>
                <span className="over-sep-sum">
                  {g.runs} run{g.runs === 1 ? "" : "s"} · {g.wickets} wkt{g.wickets === 1 ? "" : "s"}
                </span>
              </div>
              <ol className="feed">
                {g.balls.map((b) => (
                  <BallItem key={`${b.loop}-${b.seq}`} ball={b} isNew={b.seq === feed[0].seq} />
                ))}
              </ol>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
