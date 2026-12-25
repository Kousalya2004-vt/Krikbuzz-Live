import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

export default function LeadersPanel({ matchId, user, overTick, loop }) {
  const [rows, setRows] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      const data = await api(`/api/matches/${matchId}/leaderboard`, { auth: false });
      setRows(Array.isArray(data) ? data : []);
      setError("");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [matchId]);

  useEffect(() => {
    let active = true;
    api(`/api/matches/${matchId}/leaderboard`, { auth: false })
      .then((data) => {
        if (!active) return;
        setRows(Array.isArray(data) ? data : []);
        setError("");
        setLoading(false);
      })
      .catch((e) => {
        if (!active) return;
        setError(e.message);
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [matchId, overTick, loop]);

  return (
    <div className="panel-stack">
      <div className="section-head">
        <h2>Prediction leaderboard</h2>
        <button type="button" className="btn ghost small-btn" onClick={refresh} disabled={loading}>
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}

      {rows === null && loading ? (
        <div className="card skeleton" aria-busy="true">
          <div className="sk-line" />
          <div className="sk-line" />
          <div className="sk-line short" />
        </div>
      ) : rows && rows.length === 0 ? (
        <div className="empty">
          <span className="empty-icon" aria-hidden="true">
            🏆
          </span>
          <p>No predictions yet.</p>
          <p className="muted">Make a pick in the Predict tab and climb the table.</p>
        </div>
      ) : rows ? (
        <ol className="leader-list">
          {rows.map((r) => (
            <li key={r.userId} className={`leader-row ${user && r.userId === user.id ? "me" : ""}`}>
              <span className={`rank rank-${r.rank}`} aria-label={`Rank ${r.rank}`}>
                {r.rank}
              </span>
              <div className="leader-name">
                <strong>{r.name}</strong>
                {user && r.userId === user.id && <span className="you-tag">You</span>}
                <span className="muted small">
                  {r.exact} exact · {r.close} close · {r.predictions} picks
                </span>
              </div>
              <span className="leader-points">{r.points} pts</span>
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  );
}
