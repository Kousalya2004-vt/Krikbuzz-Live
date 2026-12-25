import { useEffect, useRef, useState } from "react";
import { api } from "../api";

function formatTime(iso) {
  try {
    return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  } catch {
    return "";
  }
}

export default function ChatPanel({ matchId, user, chats, onLogin }) {
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);
  const listRef = useRef(null);

  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [chats.length]);

  const submit = async (e) => {
    e.preventDefault();
    const clean = text.trim();
    if (!clean || sending) return;
    setSending(true);
    setError("");
    try {
      await api(`/api/matches/${matchId}/chat`, { method: "POST", body: { text: clean } });
      setText("");
    } catch (err) {
      setError(err.message);
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="panel-stack chat-panel">
      <div className="section-head">
        <h2>Fan chat</h2>
        <span className="muted">Be respectful · AI moderation is on</span>
      </div>

      <div className="chat-list" ref={listRef} role="log" aria-live="polite" aria-label="Fan chat messages">
        {chats.length === 0 ? (
          <div className="empty">
            <p>No messages yet.</p>
            <p className="muted">Start the conversation and cheer for your team.</p>
          </div>
        ) : (
          chats.map((m) => (
            <div key={m.id} className={`chat-msg ${user && m.userId === user.id ? "mine" : ""}`}>
              <div className="chat-head">
                <span className="chat-name">{m.name}</span>
                <span className="chat-time">{formatTime(m.createdAt)}</span>
              </div>
              <p className="chat-text">{m.text}</p>
            </div>
          ))
        )}
      </div>

      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}

      {user ? (
        <form className="chat-form" onSubmit={submit}>
          <label className="sr-only" htmlFor="chat-input">
            Chat message
          </label>
          <input
            id="chat-input"
            type="text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Say something to the fans…"
            maxLength={300}
            autoComplete="off"
          />
          <button type="submit" className="btn primary" disabled={sending || !text.trim()}>
            {sending ? "Sending…" : "Send"}
          </button>
        </form>
      ) : (
        <div className="card gate-card compact">
          <p>Log in to join the chat.</p>
          <button type="button" className="btn primary" onClick={onLogin}>
            Log in
          </button>
        </div>
      )}
      <p className="muted small">Limit: 5 messages every 10 seconds. Abuse is blocked automatically.</p>
    </div>
  );
}
