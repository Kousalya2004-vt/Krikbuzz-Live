import { useCallback, useEffect, useState } from "react";
import { api } from "../api";

const BUCKETS = [
  { value: "0-5", label: "0–5", hint: "Quiet over" },
  { value: "6-10", label: "6–10", hint: "Steady over" },
  { value: "11+", label: "11+", hint: "Big over" },
];

function scoreText(p) {
  if (!p.scored) return "Locked in · waits for the over to end";
  if (p.score === 10) return "Exact pick · +10 pts";
  if (p.score === 3) return "One bucket off · +3 pts";
  return "Missed · 0 pts";
}

export default function PredictPanel({ matchId, match, user, onLogin, overTick }) {
  const [mine, setMine] = useState(null);
  const [error, setError] = useState("");
  const [flash, setFlash] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const ctx = match?.predictionContext;
  const loop = match?.loop;
  const innings = match?.innings;
  const nextOver = match?.nextOver;

  const refreshMine = useCallback(async () => {
    if (!user) return;
    try {
      const data = await api(`/api/matches/${matchId}/predictions/mine`);
      setMine(data);
    } catch (e) {
      if (e.status === 401) setMine(null);
    }
  }, [matchId, user]);

  useEffect(() => {
    if (!user) return;
    let active = true;
    api(`/api/matches/${matchId}/predictions/mine`)
      .then((data) => {
        if (active) setMine(data);
      })
      .catch((e) => {
        if (active && e.status === 401) setMine(null);
      });
    return () => {
      active = false;
    };
  }, [matchId, user, loop, innings, nextOver, overTick]);

  const pick = async (bucket) => {
    if (!ctx || submitting) return;
    setSubmitting(true);
    setFlash("");
    setError("");
    try {
      const res = await api(`/api/matches/${matchId}/predictions`, {
        method: "POST",
        body: { innings: ctx.innings, over: ctx.nextOver, bucket },
      });
      setFlash(`Pick saved: ${res.bucketLabel} runs in over ${res.over + 1}. It locks when that over starts.`);
      window.setTimeout(() => setFlash(""), 6000);
      await refreshMine();
    } catch (e) {
      setError(e.message);
      if (e.status === 409) refreshMine();
    } finally {
      setSubmitting(false);
    }
  };

  if (!match) {
    return (
      <div className="panel-stack">
        <div className="empty">
          <p>Loading prediction window…</p>
        </div>
      </div>
    );
  }

  if (!user) {
    return (
      <div className="panel-stack">
        <div className="card gate-card">
          <h2>Predict the next over</h2>
          <p>
            Call the runs in the next over. Exact pick: <strong>+10 points</strong>. One bucket away:{" "}
            <strong>+3 points</strong>.
          </p>
          <button type="button" className="btn primary block" onClick={onLogin}>
            Log in to lock a prediction
          </button>
          <p className="muted small">
            <strong>10</strong> exact bucket · <strong>3</strong> next bucket
          </p>
        </div>
      </div>
    );
  }

  const predictions = mine?.predictions || [];
  const existing = ctx ? predictions.find((p) => p.innings === ctx.innings && p.over === ctx.nextOver) : null;
  const thisInnings = ctx ? predictions.filter((p) => p.innings === ctx.innings) : [];

  return (
    <div className="panel-stack">
      <div className="card predict-card">
        <div className="card-head">
          <h2>Predict over {ctx ? ctx.nextOver + 1 : "–"}</h2>
          <span className="points-pill" aria-label={`Your total points: ${mine?.points ?? 0}`}>
            {mine?.points ?? 0} pts
          </span>
        </div>
        <p className="muted">
          {ctx?.inProgress
            ? `Over ${ctx.currentOver + 1} is in progress. You are picking the next over.`
            : "The over has not started. Picks lock on the first ball."}
        </p>

        {flash && (
          <p className="notice success" role="status">
            {flash}
          </p>
        )}
        {error && (
          <p className="notice error" role="alert">
            {error}
          </p>
        )}

        {existing ? (
          <div className="locked-pick" role="status">
            <span className="check" aria-hidden="true">
              ✓
            </span>
            <div>
              <p>
                You picked <strong>{existing.bucketLabel} runs</strong> for over {existing.over + 1}.
              </p>
              <p className="muted">{scoreText(existing)}</p>
            </div>
          </div>
        ) : (
          <div className="bucket-row" role="group" aria-label="Choose runs for the next over">
            {BUCKETS.map((b) => (
              <button
                key={b.value}
                type="button"
                className="bucket-btn"
                onClick={() => pick(b.value)}
                disabled={submitting}
              >
                <span className="bucket-label">{b.label}</span>
                <span className="bucket-hint">{b.hint}</span>
              </button>
            ))}
          </div>
        )}
        <p className="muted small">
          Scoring: 10 points for the right bucket, 3 points for the next bucket, 0 otherwise.
        </p>
      </div>

      <div className="section-head">
        <h2>Your picks this innings</h2>
        <span className="muted">
          {mine?.points ?? 0} total pts in this match
        </span>
      </div>

      {thisInnings.length === 0 ? (
        <div className="empty">
          <p>No picks yet this innings.</p>
          <p className="muted">Pick a bucket above before the next over starts.</p>
        </div>
      ) : (
        <ul className="pick-list">
          {thisInnings.map((p) => (
            <li key={p.id} className={`pick-item ${p.scored ? "scored" : ""}`}>
              <div>
                <strong>Over {p.over + 1}</strong>
                <span className="muted"> · {p.bucketLabel} runs</span>
              </div>
              <span className={`pick-score ${p.scored ? (p.score > 0 ? "good" : "miss") : ""}`}>
                {scoreText(p)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
