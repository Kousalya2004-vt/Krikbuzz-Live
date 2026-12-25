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
  const feed = [...balls].reverse();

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
      ) : (
        <ol className="feed">
          {feed.map((b) => (
            <BallItem key={`${b.loop}-${b.seq}`} ball={b} isNew={b.seq === feed[0].seq} />
          ))}
        </ol>
      )}
    </div>
  );
}
