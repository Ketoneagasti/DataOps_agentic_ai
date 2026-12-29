import Icon from "./Icon.jsx";
import Playground from "./Playground.jsx";
import Activity from "./Activity.jsx";
import {traceReducer} from "./trace.js";
import {useReducer} from "react";
import { createPortal } from "react-dom";
import Board, { useQueue } from "./Board.jsx";
import { readFinalReply } from "./chat.js";
import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";

// Must match APP_NAME in server.py.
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
      `Cannot reach the ADK server at ${API}. Is "python server.py" running? (${e.message})`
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

// Calls /run_sse and returns one answer for the entire turn.
async function sendMessage(sessionId, text, onActivity) {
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

  return readFinalReply(res.body, onActivity);
}

const clearedKey = "inventory.cleared.v1";
const alertId = ({run, task, attempt, time}) => JSON.stringify([run, task, attempt, time]);

function readCleared() {
  try {
    return new Set(JSON.parse(localStorage.getItem(clearedKey)));
  } catch {
    return new Set();
  }
}

export default function App() {
  const queue = useQueue();
  const [trace, dispatch] = useReducer(traceReducer, null);
  const [expiry, setExpiry] = useState(0);
  useEffect(() => {
    if (!expiry) return;
    const timer = setTimeout(() => setExpiry(0), Math.max(0, expiry - Date.now()));
    return () => clearTimeout(timer);
  }, [expiry]);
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
    dispatch({type:"reset"});
    setExpiry(0);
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
    const pane = bottomRef.current?.parentElement;
    if (pane) pane.scrollTop = pane.scrollHeight;
  }, [messages, busy]);

  const [monitor, setMonitor] = useState(undefined);
  const [cleared, setCleared] = useState(readCleared);
  const alerts = monitor?.failures ?? [];
  const visible = alerts.filter(alert => !cleared.has(alertId(alert)));
  const hiddenCount = alerts.length - visible.length;

  function saveCleared(ids) {
    const recent = [...ids].slice(-1000);
    setCleared(new Set(recent));
    try {
      localStorage.setItem(clearedKey, JSON.stringify(recent));
    } catch {
      // Keep dismissals in memory when browser storage is unavailable.
    }
  }
  useEffect(() => {
    let active = true;
    let timer;
    async function refresh() {
      try {
        const response = await fetch("/inventory-alerts", { signal: AbortSignal.timeout(8000) });
        const data = response.ok ? await response.json() : null;
        if (active) setMonitor(data);
      } catch {
        if (active) setMonitor(null);
      }
      if (active) timer = setTimeout(refresh, 15000);
    }
    refresh();
    return () => { active = false; clearTimeout(timer); };
  }, []);

  const handleSend = async (e, investigation) => {
    e.preventDefault();
    const text = investigation || input.trim();
    if (!text || busy || !sessionId) return;

    if (!investigation) setInput("");
    setError("");
    setBusy(true);
    dispatch({type:"begin",at:Date.now()});
    setExpiry(0);
    if (investigation && window.innerWidth <= 960) document.querySelector(".chat")?.scrollIntoView();
    const shown = investigation?.startsWith("confirm ") ? text.slice(0, text.lastIndexOf(" ")) : text;
    setMessages((m) => [...m, { role: "user", author: "you", text: shown }]);

    try {
      const answer = await sendMessage(sessionId, text, (agent, tool, state, id) => {
        dispatch({type:"step", agent, tool, state, id, at:Date.now()});
      });
      dispatch({type:"finish",at:Date.now()});
      if (answer.preview) setExpiry(Date.now()+300000);
      if (text.startsWith("confirm ")) queue.refresh();
      const reply = typeof answer === "string" ? { text: answer } : answer;
      setMessages((m) => [...m, { role: "agent", author: "assistant", ...reply }]);
    } catch (err) {
      dispatch({type:"finish",at:Date.now(),failed:true});
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
    <header className="top"><div><i className="brand"><Icon name="pulse" size={24}/></i><b>DataOps</b><h1>Incident Command Center</h1></div>
      <Playground/>
      <span className={sessionId ? "online" : ""}>{sessionId ? "AI session ready" : connecting ? "Connecting" : "AI offline"}</span>
    </header>
    <div className="workspace">
      <Board prediction={monitor?.prediction} queue={queue} alerts={monitor ? visible.length : null} ask={handleSend} disabled={busy || !sessionId || !!expiry}>
      <section className="monitor" aria-label="Inventory pipeline monitoring">
        <div className="monitor-bar">
          <span role="status">
          {monitor === undefined ? "Checking inventory logs…" : !monitor
            ? "Inventory monitoring unavailable. Check the Airflow logs."
            : `Inventory · ${visible.length} visible alert${visible.length === 1 ? "" : "s"} · Checked ${new Date(monitor.checked).toLocaleTimeString()}`}
          </span>
          {hiddenCount > 0 && <button onClick={() => saveCleared([])}>Restore ({hiddenCount})</button>}
          {visible.length > 0 && <button onClick={() => saveCleared([...cleared, ...visible.map(alertId)])}>Clear all</button>}
        </div>
        {visible.map(({run, task, time, attempt}) => (
          <div className="failure" key={JSON.stringify([run, task, attempt])}>
            <span><strong>{task}</strong> · {new Date(time).toLocaleString()} · Attempt {attempt}
              <br /><small>{run}</small>
            </span>
            <div className="alert-actions">
            <button disabled={busy || !sessionId} onClick={e => handleSend(e,
              `Perform a full investigation of inventory_pipeline_demo, task ${task}, run ID ${run}. Include similar resolved incidents and their fixes.`
            )}>Investigate</button>
            <button disabled={busy || !sessionId || !!expiry} onClick={e => handleSend(e,
              `Correlate GitHub changes with the failure of inventory_pipeline_demo, task ${task}, run ID ${run}. Include commit links and evidence.`
            )}>Compare changes</button>
            <button disabled={busy || !sessionId || !!expiry} onClick={e => handleSend(e,
              `Analyze blast radius and business impact for inventory_pipeline_demo, task ${task}, run ID ${run}.`
             )}>Blast radius</button>
            <button disabled={busy || !sessionId || !!expiry} onClick={e => handleSend(e,
              `Generate a full RCA and postmortem report for inventory_pipeline_demo, task ${task}, run ID ${run}.`
            )}>Generate RCA</button>
            {task === "load_inventory" && !run.startsWith("heal__") && <>
              <button disabled={busy || !sessionId} onClick={e => handleSend(e,
                `Preview recovery of inventory_pipeline_demo load_inventory for original run ID ${run}`
              )}>Review recovery</button>
              <button disabled={busy || !sessionId} onClick={e => handleSend(e,
                `Check recovery status for inventory_pipeline_demo original run ID ${run}`
              )}>Recovery status</button>
            </>}
            <button className="clear-alert" aria-label={`Clear ${task} alert for ${run}`}
              onClick={() => saveCleared([...cleared, alertId({run, task, time, attempt})])}>Clear</button>
            </div>
          </div>
        ))}
      {monitor && !visible.length && <p>No visible inventory failures.</p>}
      </section>
      </Board>
      <div className="chat">
      <header className="chat-header">
        <h2><Icon name="star" size={21}/> Incident assistant</h2>
        <button onClick={startNewChat} disabled={busy || connecting}><Icon name="plus"/>New chat</button>
      </header>
      {trace && <Activity key={trace.start} trace={trace}/>}
      {expiry > 0 && <strong className="pending">Approval pending · {messages.at(-1)?.preview?.action}</strong>}
      <main className="chat-messages">
        {messages.length === 0 && !busy && (
          <section className="welcome">
            <div className="orb"><Icon name="star" size={34}/></div>
            <h2>What can I help with?</h2>
            <p>Choose an incident to investigate or ask a question about your queue.</p>
            {[
              ["alert","Show critical incidents","List recent P1 incidents and their owners."],
              ["user","Check on-hold tickets","How many incidents are on hold?"],
              ["time","Find previous fixes","Find previous fixes for inventory database connection timeouts."]
            ].map(([icon,title,prompt])=><button key={title} disabled={!sessionId} onClick={e=>handleSend(e,prompt)}>
              <Icon name={icon}/>{title}<Icon name="arrow"/></button>)}
          </section>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>
            <div className="author">{m.author}</div>
            {m.impact && <Impact report={m.impact} />}
            {m.preview ? (
              <div className="change-preview">
                <strong>Review {m.preview.action} {m.preview.number}</strong>
                {m.preview.summary && <p>{m.preview.summary}</p>}
                {Object.entries(m.preview.changes).map(([field, value]) => (
                  <p key={field}><b>{field === "comments" ? "Customer-visible comment" : field.replaceAll("_", " ")}</b> · {value}</p>
                ))}
                {i === messages.length - 1 && expiry > 0 && <>
                  <small>Expires in 5 minutes. Sending another message discards this preview.</small>
                  <div>
                    <button className={m.preview.action === "delete" ? "danger" : ""} disabled={busy} onClick={e => handleSend(e, m.preview.command)}>
                      {m.preview.action === "delete" ? "Delete permanently" : "Confirm "+m.preview.action}
                    </button>
                    <button disabled={busy} onClick={e => handleSend(e, "cancel")}>Cancel</button>
                  </div>
                </>}
              </div>
            ) : m.role === "agent" && /^# RCA and postmortem draft/m.test(m.text) ? (
              <Report text={m.text}/>
            ) : m.role === "agent" ? (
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
        <input aria-label="Message the incident assistant"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder={
            sessionId ? "Ask about an incident…" : connecting ? "Connecting…" : "Not connected"
          }
          disabled={busy || !sessionId}
        />
        <button type="submit" aria-label="Send message" disabled={busy || !sessionId || !input.trim()}>
          <Icon name="send" size={19}/>
        </button>
      </form>
      </div>
    </div>
    </>
  );
}

function Impact({report}) {
  return <section className="impact">
    <strong>Blast radius · {report.mode}</strong>
    <small>{report.dag} · {report.run || "No run supplied"}</small>
    <p>{report.downstream_at_risk.length} downstream tasks at risk</p>
    {report.nodes.map(({task,state,timestamp}, i) =>
      <div key={task} className={"step "+state}>
        <b>{i ? "↳ " : ""}{task}</b> · {state}
        {timestamp && <small>{timestamp}</small>}
      </div>)}
    {report.consumers.map(item => <details key={item.name}>
      <summary>{item.example ? "Example" : "Potential impact"} · {item.name}</summary>
      <div>{item.risk}</div>
      <div>{item.owner} · {item.check}</div>
    </details>)}
    <small>{report.scope}</small>
  </section>;
}

function Report({text}) {
  const start = text.search(/^# RCA and postmortem draft/m);
  const [draft, setDraft] = useState(text.slice(start));
  const [editing, setEditing] = useState(false);
  const dialog = useRef(null);
  const filename = text.match(/\bINC\d+\b/i)?.[0] || "inventory";
  function download() {
    const url = URL.createObjectURL(new Blob([draft], {type:"text/markdown;charset=utf-8"}));
    const link = document.createElement("a");
    link.href = url;
    link.download = "RCA-"+filename+".md";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <>
    {start > 0 && <p>{text.slice(0,start)}</p>}
    <strong>{draft.split("\n")[0].replace(/^# /,"")}</strong>
    <div className="report-actions">
      <button onClick={() => dialog.current.showModal()}>Review draft</button>
      <button disabled={!draft.trim()} onClick={download}>Download .md</button>
    </div>
    {createPortal(<dialog className="report" ref={dialog} aria-label="Review postmortem">
      <div className="report-actions">
        <button onClick={() => setEditing(!editing)}>{editing ? "Preview" : "Edit Markdown"}</button>
        <button disabled={!draft.trim()} onClick={download}>Download .md</button>
        <button disabled={editing || !draft.trim()} onClick={() => window.print()}>Print / Save PDF</button>
        <button onClick={() => dialog.current.close()}>Close</button>
      </div>
      <small>Edits stay in this chat until you reload or start a new chat. Review sensitive details before exporting.</small>
      {editing ? <textarea aria-label="Postmortem Markdown" value={draft} onChange={e => setDraft(e.target.value)}/> :
        <article><ReactMarkdown components={{img: () => null}}>{draft}</ReactMarkdown></article>}
    </dialog>, document.body)}
  </>;
}
