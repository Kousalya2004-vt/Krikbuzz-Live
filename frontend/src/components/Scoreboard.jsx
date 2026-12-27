function oversToDecimal(overs) {
  const [o, b] = String(overs ?? "0.0")
    .split(".")
    .map((n) => Number(n) || 0);
  return o + b / 6;
}

function strikeRate(runs, balls) {
  return balls > 0 ? ((Number(runs) / Number(balls)) * 100).toFixed(1) : "0.0";
}

export default function Scoreboard({ match, balls, status, cached }) {
  if (!match) {
    return (
      <section className="scoreboard skeleton" aria-busy="true" aria-label="Loading scorecard">
        <div className="sk-line lg" />
        <div className="sk-line" />
        <div className="sk-line short" />
        <div className="sb-grid">
          <div className="sk-box" />
          <div className="sk-box" />
        </div>
      </section>
    );
  }

  const sc = match.scorecard || {};
  const chasing = sc.target != null;
  const latest = balls.length ? balls[balls.length - 1] : null;
  const inningsLabel = sc.innings === 2 ? "2nd innings" : "1st innings";
  const ballsLeft = Math.max(0, 120 - Number(sc.legalBalls ?? 0));
  const bowler = sc.bowler || {};
  const bowlerOvers = oversToDecimal(bowler.overs);
  const econ = bowlerOvers > 0 ? (Number(bowler.runs || 0) / bowlerOvers).toFixed(2) : "0.00";
  const connLabel =
    status === "live"
      ? "Live"
      : status === "reconnecting"
      ? "Reconnecting…"
      : status === "offline"
      ? "Offline"
      : "Connecting…";

  const batters = [
    { ...(sc.striker || {}), onStrike: true },
    { ...(sc.nonStriker || {}), onStrike: false },
  ];

  return (
    <section className="scoreboard" aria-label="Live scorecard">
      <div className="sb-top">
        <div>
          <p className="sb-eyebrow">Krikbuzz live</p>
          <h2 className="sb-match">{match.name}</h2>
          <p className="sb-venue">{match.venue}</p>
        </div>
        <div className="sb-top-right">
          <span className={`conn-pill ${status}`}>
            <span className="conn-dot" aria-hidden="true" />
            {connLabel}
          </span>
          <span className="sb-innings">{inningsLabel}</span>
        </div>
      </div>

      {cached && (
        <p className="notice warn" role="status">
          You are offline. This is the last saved scorecard.
        </p>
      )}

      <div className="sb-main">
        <div className="sb-team">
          <span className="sb-in" aria-hidden="true">
            IN
          </span>
          <div>
            <p className="sb-team-name">{sc.battingTeam}</p>
            <p className="sb-team-sub">Batting · {inningsLabel}</p>
          </div>
        </div>
        <div className="sb-score-wrap">
          <p className="sb-score">
            {sc.runs}
            <span className="slash">/</span>
            <span className="wkts">{sc.wickets}</span>
          </p>
          <p className="sb-rate">
            <strong>{sc.overs}</strong> / 20 ov · RR <strong>{Number(sc.runRate ?? 0).toFixed(2)}</strong>
            {chasing && (
              <>
                {" "}
                · RRR <strong>{Number(sc.requiredRunRate ?? 0).toFixed(2)}</strong>
              </>
            )}
          </p>
        </div>
      </div>

      <p className="sb-strip">
        {chasing ? (
          <>
            <strong>{sc.battingTeam}</strong> need <strong>{sc.runsNeeded}</strong> runs from{" "}
            <strong>{sc.ballsRemaining}</strong> balls to beat {sc.bowlingTeam} ({sc.target - 1}).
          </>
        ) : (
          <>
            <strong>{ballsLeft}</strong> balls left in the innings · {sc.bowlingTeam} in the field
          </>
        )}
      </p>

      <div className="latest-bar">
        <p className="latest-label">
          <span className="live-dot" aria-hidden="true" /> Latest ball{" "}
          {latest && <span className="latest-over">{latest.overLabel}</span>}
        </p>
        <p className="latest-text">{latest ? latest.commentary : "Waiting for the first ball of the innings…"}</p>
      </div>

      <div className="sb-grid">
        <div className="sb-panel over-panel">
          <div className="panel-head">
            <h3>This over</h3>
            <span className="muted">Tap-free live ticker</span>
          </div>
          <div className="over-chips" aria-label="Runs in the current over">
            {(sc.thisOver || []).length === 0 ? (
              <p className="muted">New over. Waiting for the first delivery.</p>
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

        <div className="sb-panel">
          <div className="panel-head">
            <h3>At the crease</h3>
            <span className="muted">R · B · SR</span>
          </div>
          <table className="crease-table">
            <thead>
              <tr>
                <th scope="col">Batter</th>
                <th scope="col">R</th>
                <th scope="col">B</th>
                <th scope="col">SR</th>
              </tr>
            </thead>
            <tbody>
              {batters.map((b, i) => (
                <tr key={i}>
                  <td>
                    {b.name}
                    {b.onStrike && <span className="strike-dot" aria-label="on strike" title="On strike" />}
                  </td>
                  <td>{b.runs ?? 0}</td>
                  <td>{b.balls ?? 0}</td>
                  <td>{strikeRate(b.runs ?? 0, b.balls ?? 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="sb-panel">
          <div className="panel-head">
            <h3>Bowling</h3>
            <span className="muted">Current spell</span>
          </div>
          <div className="bowler-line">
            <span className="bowler-avatar" aria-hidden="true">
              {(bowler.name || "?").charAt(0)}
            </span>
            <div>
              <p className="bowler-name">{bowler.name || "—"}</p>
              <p className="muted small">{sc.bowlingTeam}</p>
            </div>
          </div>
          <div className="stat-tiles">
            <div className="stat-tile">
              <span className="stat-label">O</span>
              <span className="stat-value">{bowler.overs ?? "0.0"}</span>
            </div>
            <div className="stat-tile">
              <span className="stat-label">R</span>
              <span className="stat-value">{bowler.runs ?? 0}</span>
            </div>
            <div className="stat-tile">
              <span className="stat-label">W</span>
              <span className="stat-value">{bowler.wickets ?? 0}</span>
            </div>
            <div className="stat-tile">
              <span className="stat-label">ECON</span>
              <span className="stat-value">{econ}</span>
            </div>
          </div>
        </div>
      </div>

      <div className="sr-only" aria-live="polite">
        {latest ? `Ball ${latest.overLabel}: ${latest.commentary}` : ""}
      </div>
    </section>
  );
}
