import { useRef, useState } from "react";
import { api } from "../api";

const SUGGESTIONS = [
  "Who is the top scorer?",
  "What is the current score?",
  "Who is on strike?",
  "How many runs are needed to win?",
  "Who has taken the most wickets?",
];

export default function AskPanel({ matchId }) {
  const [question, setQuestion] = useState("");
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [listening, setListening] = useState(false);
  const [voiceError, setVoiceError] = useState("");
  const inputRef = useRef(null);
  const recognitionRef = useRef(null);

  const SpeechRecognition =
    typeof window !== "undefined" ? window.SpeechRecognition || window.webkitSpeechRecognition : null;

  const ask = async (q) => {
    const clean = (q || "").trim();
    if (!clean || loading) return;
    setLoading(true);
    setError("");
    try {
      const res = await api(`/api/matches/${matchId}/ask`, {
        method: "POST",
        body: { question: clean },
      });
      setHistory((prev) => [{ question: clean, answer: res.answer, source: res.source }, ...prev].slice(0, 12));
      setQuestion("");
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  };

  const startVoice = () => {
    if (!SpeechRecognition) return;
    try {
      const rec = new SpeechRecognition();
      rec.lang = "en-IN";
      rec.interimResults = false;
      rec.maxAlternatives = 1;
      recognitionRef.current = rec;
      rec.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        setQuestion(transcript);
        ask(transcript);
      };
      rec.onerror = (event) => {
        setVoiceError(
          event.error === "not-allowed"
            ? "Microphone permission was denied."
            : "Voice input failed. Please type your question."
        );
        setListening(false);
      };
      rec.onend = () => setListening(false);
      setVoiceError("");
      setListening(true);
      rec.start();
    } catch {
      setListening(false);
      setVoiceError("Voice input is not available right now.");
    }
  };

  return (
    <div className="panel-stack ask-panel">
      <div className="section-head">
        <h2>Ask the match</h2>
        <span className="muted">Answers come only from stored match data</span>
      </div>

      <div className="suggestions" role="group" aria-label="Suggested questions">
        {SUGGESTIONS.map((s) => (
          <button key={s} type="button" className="suggestion" onClick={() => ask(s)} disabled={loading}>
            {s}
          </button>
        ))}
      </div>

      <form
        className="ask-form"
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
      >
        <label className="sr-only" htmlFor="ask-input">
          Your question about the match
        </label>
        <input
          id="ask-input"
          ref={inputRef}
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. Who is the top scorer?"
          maxLength={400}
          autoComplete="off"
        />
        {SpeechRecognition && (
          <button
            type="button"
            className={`btn icon-btn ${listening ? "listening" : ""}`}
            onClick={startVoice}
            aria-label={listening ? "Listening… tap to stop" : "Ask by voice"}
            aria-pressed={listening}
            title="Ask by voice"
          >
            🎙️
          </button>
        )}
        <button type="submit" className="btn primary" disabled={loading || !question.trim()}>
          {loading ? "Thinking…" : "Ask"}
        </button>
      </form>

      {listening && (
        <p className="notice" role="status">
          Listening… speak your question.
        </p>
      )}
      {voiceError && (
        <p className="notice warn" role="alert">
          {voiceError}
        </p>
      )}
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}

      {loading && (
        <div className="card answer-card loading" aria-busy="true">
          <div className="sk-line" />
          <div className="sk-line short" />
        </div>
      )}

      {history.length === 0 && !loading ? (
        <div className="empty">
          <span className="empty-icon" aria-hidden="true">
            🤖
          </span>
          <p>Ask anything about this match.</p>
          <p className="muted">Scores, top scorer, strike rate, chase maths, predictions and more.</p>
        </div>
      ) : (
        <div className="qa-list" aria-live="polite">
          {history.map((item, i) => (
            <article key={i} className="card answer-card">
              <p className="qa-question">{item.question}</p>
              <p className="qa-answer">{item.answer}</p>
              <span className={`ai-tag ${item.source === "llm" ? "llm" : ""}`}>
                {item.source === "llm" ? "AI · grounded in data" : "From match data"}
              </span>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
