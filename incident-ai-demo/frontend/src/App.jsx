import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";

// Must match the agent package folder name (incident_agent/).
const APP_NAME = import.meta.env.VITE_APP_NAME || "incident_agent";
const USER_ID = "web-user";
const API = "/adk"; // proxied to the ADK server by vite.config.js

async function createSession() {
  let res;
  try {
    res = await fetch(`${API}/apps/${APP_NAME}/users/${USER_ID}/sessions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
      signal: AbortSignal.timeout(10000),
    });
  } catch (e) {
    throw new Error(
      `Cannot reach the ADK server at ${API}. Is "adk api_server --port 8000 ." running? (${e.message})`
    );
  }
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`Could not create session (HTTP ${res.status}): ${body.slice(0, 200)}`);
  }
  const data = await res.json();
  if (!data.id) {
    throw new Error(`Unexpected session response: ${JSON.stringify(data).slice(0, 200)}`);
  }
  return data.id;
}

// Calls /run_sse and displays completed assistant replies.
async function sendMessage(sessionId, text, onReply) {
  const res = await fetch(`${API}/run_sse`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      app_name: APP_NAME,
      user_id: USER_ID,
      session_id: sessionId,
      new_message: { role: "user", parts: [{ text }] },
      streaming: false,
    }),
  });
  if (!res.ok) throw new Error(`Agent request failed (HTTP ${res.status})`);

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    // SSE events are separated by a blank line.
    let idx;
    while ((idx = buffer.indexOf("\n\n")) !== -1) {
      const raw = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const dataLines = raw
        .split("\n")
        .filter((l) => l.startsWith("data:"))
        .map((l) => l.slice(5).trim());
      if (!dataLines.length) continue;

      const event = JSON.parse(dataLines.join("\n"));
      if (event.error_message || event.error_code) {
        throw new Error(event.error_message || `Agent error: ${event.error_code}`);
      }
      const parts = event.content?.parts ?? [];
      if (parts.some((p) => p.functionCall || p.functionResponse || p.function_call || p.function_response)) continue;
      const reply = parts
        .filter((p) => !p.thought)
        .map((p) => p.text)
        .filter(Boolean)
        .join("\n");
      if (reply && !event.partial) {
        onReply({ author: "assistant", text: reply });
      }
    }
  }
}

export default function App() {
  const [sessionId, setSessionId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const [error, setError] = useState("");
  const bottomRef = useRef(null);

  // Create a session on first load and whenever the user starts a new chat.
  const startNewChat = async () => {
    setError("");
    setMessages([]);
    setSessionId(null);
    setConnecting(true);
    try {
      setSessionId(await createSession());
    } catch (e) {
      setError(e.message);
    } finally {
      setConnecting(false);
    }
  };

  useEffect(() => {
    startNewChat();
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, busy]);

  const handleSend = async (e) => {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy || !sessionId) return;

    setInput("");
    setError("");
    setBusy(true);
    setMessages((m) => [...m, { role: "user", author: "you", text }]);

    try {
      await sendMessage(sessionId, text, (reply) =>
        setMessages((m) => [...m, { role: "agent", ...reply }])
      );
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="chat">
      <header className="chat-header">
        <h1>Incident AI Chat</h1>
        <button onClick={startNewChat} disabled={busy}>
          New chat
        </button>
      </header>

      <main className="chat-messages">
        {messages.length === 0 && !busy && (
          <p className="hint">Ask the incident agent about an incident.</p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            <div className="author">{m.author}</div>
            {m.role === "agent" ? (
              <div className="text markdown">
                <ReactMarkdown>{m.text}</ReactMarkdown>
              </div>
            ) : (
              <div className="text">{m.text}</div>
            )}
          </div>
        ))}
        {busy && <div className="bubble agent typing">Thinking…</div>}
        {error && (
          <div className="error">
            {error}
            {!sessionId && !connecting && (
              <div>
                <button className="retry" onClick={startNewChat}>
                  Retry
                </button>
              </div>
            )}
          </div>
        )}
        <div ref={bottomRef} />
      </main>

      <form className="chat-input" onSubmit={handleSend}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            sessionId ? "Type a message…" : connecting ? "Connecting…" : "Not connected"
          }
          disabled={busy || !sessionId}
        />
        <button type="submit" disabled={busy || !sessionId || !input.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}
