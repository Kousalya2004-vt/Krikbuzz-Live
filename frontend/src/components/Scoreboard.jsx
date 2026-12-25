export default function Scoreboard({ match, balls, status, cached }) {
  if (!match) {
    return (
      <section className="scoreboard skeleton" aria-busy="true" aria-label="Loading scorecard">
        <div className="sk-line lg" />
        <div className="sk-line" />
        <div className="sk-line short" />
        <div className="sk-grid">
          <div className="sk-box" />
          <div className="sk-box" />
        </div>
      </section>
    );
  }

  const sc = match.scorecard || {};
  const chasing = sc.target != null;
  const latest = balls.length ? balls[balls.length - 1] : null;
  const connLabel =
    status === "live"
      ? "Live"
      : status === "reconnecting"
      ? "Reconnecting…"
      : status === "offline"
      ? "Offline"
      : "Connecting…";

  return (
    <section className="scoreboard" aria-label="Live scorecard">
      <div className="sb-top">
        <div>
          <p className="sb-venue">{match.venue}</p>
          <p className="sb-match">{match.name}</p>
        </div>
        <span className={`conn-pill ${status}`}>
          <span className="conn-dot" aria-hidden="true" />
          {connLabel}
        </span>
      </div>

      {cached && (
        <p className="notice warn" role="status">
          You are offline. This is the last saved scorecard.
        </p>
      )}

      <div className="sb-main">
        <div className="sb-team">
          <span className="sb-short">{sc.battingShort}</span>
          <span className="sb-score">
            {sc.runs}
            <span className="slash">/</span>
            {sc.wickets}
          </span>
        </div>
        <div className="sb-meta">
          <div>
            <strong>{sc.overs}</strong> <span>/ 20 overs</span>
          </div>
          <div>
            CRR <strong>{Number(sc.runRate ?? 0).toFixed(2)}</strong>
          </div>
          {chasing && (
            <div>
              RRR <strong>{Number(sc.requiredRunRate ?? 0).toFixed(2)}</strong>
            </div>
          )}
        </div>
      </div>

      {chasing ? (
        <p className="sb-chase">
          <strong>{sc.battingTeam}</strong> need <strong>{sc.runsNeeded}</strong> runs from{" "}
          <strong>{sc.ballsRemaining}</strong> balls to beat {sc.bowlingTeam} ({sc.target - 1}).
        </p>
      ) : (
        <p className="sb-chase">
          <strong>{sc.battingTeam}</strong> batting first vs {sc.bowlingTeam} · innings {sc.innings}
        </p>
      )}

      <div className="sb-grid">
        <div className="sb-box">
          <h3 className="sb-label">At the crease</h3>
          <p>
            <span className="strike-dot" aria-hidden="true" />
            <span className="sr-only">On strike:</span> {sc.striker?.name}{" "}
            <b>{sc.striker?.runs}</b> <span className="muted">({sc.striker?.balls})</span>
          </p>
          <p>
            {sc.nonStriker?.name} <b>{sc.nonStriker?.runs}</b>{" "}
            <span className="muted">({sc.nonStriker?.balls})</span>
          </p>
        </div>
        <div className="sb-box">
          <h3 className="sb-label">Bowling</h3>
          <p>{sc.bowler?.name}</p>
          <p>
            <b>
              {sc.bowler?.wickets}/{sc.bowler?.runs}
            </b>{" "}
            <span className="muted">({sc.bowler?.overs} ov)</span>
          </p>
        </div>
      </div>

      <div className="sb-over">
        <h3 className="sb-label">This over</h3>
        <div className="over-chips" aria-label="Runs in the current over">
          {(sc.thisOver || []).length === 0 ? (
            <span className="muted">New over</span>
          ) : (
            sc.thisOver.map((s, i) => (
              <span
                key={i}
                className={`chip ${
                  s === "W" ? "w" : s === "4" || s === "6" ? "boundary" : ["wd", "nb", "lb"].includes(s) ? "extra" : ""
                }`}
              >
                {s}
              </span>
            ))
          )}
        </div>
      </div>

      <div className="sr-only" aria-live="polite">
        {latest ? `Ball ${latest.overLabel}: ${latest.commentary}` : ""}
      </div>
    </section>
  );
}
