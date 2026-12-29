import Icon from "./Icon.jsx";
import { useEffect, useState } from "react";

export function useQueue() {
  const [data, setData] = useState(null);
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);
  const refresh = () => setVersion(v => v + 1);
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      setLoading(true);
      try {
        const response = await fetch("/incident-queue", { headers: {"X-Command-Center":"1"},
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(20000)]) });
        const next = await response.json();
        if (!response.ok || !Array.isArray(next.incidents)) throw Error();
        if (!controller.signal.aborted) { setData(next); setFailed(false); }
      } catch {
        if (!controller.signal.aborted) setFailed(true);
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
          timer = setTimeout(load, 60000);
        }
      }
    }
    load();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [version]);
  return {data, failed, loading, refresh};
}

const owner = row => row.assigned_to || "Unassigned";
const priority = row => row.priority.match(/^[P]?([1-5])\b/i)?.[1];
export default function Board({queue, prediction, alerts, children, ask, disabled}) {
  const {data, failed, loading, refresh} = queue;
  const [filter, setFilter] = useState("All open");
  const [query, setQuery] = useState("");
  const [tab, setTab] = useState("Incident queue");
  const [expanded, setExpanded] = useState(null);
  const recent = prediction?.warnings.filter(w => !w.historical).length;
  const queueOpen = tab === "Incident queue";
  const rows = data?.incidents ?? [];
  const groups = {
    "All open": rows,
    "Critical · P1": rows.filter(r => priority(r) === "1"),
    "High · P2": rows.filter(r => priority(r) === "2"),
    "Unassigned": rows.filter(r => !r.assigned_to)
  };
  const matches = groups[filter].filter(r => Object.values(r).join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  return <section className="board">
    <div className="line"><h2>Incident overview</h2>
      <button onClick={refresh} disabled={loading}><Icon name="refresh"/>{loading ? "Refreshing…" : "Refresh"}</button></div>
    <p className="meta">ServiceNow · {data?.limited ? "100 most recently updated open incidents" : "Open incidents · up to 100"}
      {data && " · " + new Date(data.checked).toLocaleTimeString()}</p>
    {failed && <p className="error" role="status">ServiceNow unavailable. {data ? "Showing the last snapshot." : "Check the instance and credentials."}</p>}
    <div className="metrics">{Object.entries(groups).map(([label, list], i) =>
      <button key={label} aria-pressed={queueOpen && filter===label} onClick={() => {setFilter(label); setTab("Incident queue"); setQuery("");}}>
        <span className="metricIcon"><Icon size={20} name={["box","alert","high","user"][i]}/></span>
        <span>{label}</span><strong>{data ? list.length : "—"}</strong>
      </button>)}</div>
    {recent > 0 && tab!=="Early warnings" && <button className="attention" onClick={()=>setTab("Early warnings")}>
      <Icon name="alert"/>{recent} recent inventory {recent===1?"warning":"warnings"} &middot; Review risks <Icon name="arrow"/></button>}
    <div className="panel queue">
      <nav aria-label="Incident views">{["Incident queue","Airflow alerts","Early warnings"].map((name,i)=>
        <button key={name} aria-pressed={tab===name} onClick={()=>setTab(name)}>{name}
          <span>{[data?rows.length:null,alerts,prediction?.warnings.length][i] ?? "\u2014"}</span></button>)}</nav>
      {tab==="Early warnings" ? <Forecast prediction={prediction} ask={ask} disabled={disabled}/> : !queueOpen ? children : <>
        <div className="line search"><label><Icon name="search"/><input type="search" aria-label="Search incidents" placeholder="Search incidents or owners" value={query} onChange={e => setQuery(e.target.value)}/></label>
          <span>{filter} &middot; {data ? matches.length : "\u2014"}</span></div>
        <div className="table"><table><thead><tr><th>Priority</th><th>Incident</th><th>State / owner</th><th>Actions</th></tr></thead>
          <tbody>{matches.map(r => <tr key={r.number}>
            <td><b className={"tag p"+priority(r)}>{priority(r) ? "P"+priority(r) : r.priority || "—"}</b></td>
            <td><button className="link" disabled={disabled} onClick={e => ask(e,r.number)}>{r.number}</button><div>{r.short_description}</div></td>
            <td><span className="state">{r.state}</span><small>{owner(r)}</small></td>
            <td className="actions"><button disabled={disabled} onClick={e => ask(e,"Perform a full investigation of "+r.number)}>Investigate</button>
              <button className="more" aria-expanded={expanded===r.number} aria-label={"More actions for "+r.number}
                onClick={()=>setExpanded(expanded===r.number?null:r.number)}>&bull;&bull;&bull;</button>
              {expanded===r.number && <section className="extras">
                <button disabled={disabled} onClick={e => ask(e,"Find similar resolved incidents for "+r.number+" and cite their recorded fixes.")}>Similar fixes</button>
                <button disabled={disabled} onClick={e => ask(e,"Analyze blast radius and business impact for "+r.number)}>Blast radius</button>
                <button disabled={disabled} onClick={e => ask(e,"Generate a full RCA and postmortem report for "+r.number)}>Generate RCA</button>
              </section>}</td>
          </tr>)}</tbody></table>
          {!matches.length && <p className="empty">{data ? "No matching incidents" : loading ? "Reading ServiceNow…" : "Queue unavailable"}</p>}
        </div>
      </>}
    </div>
  </section>;
}

function Forecast({prediction, ask, disabled}) {
  if (!prediction) return <p className="meta">Early warnings unavailable until inventory logs load.</p>;
  const {warnings, history} = prediction;
  const enough = history.some(row => row.total >= 3);
  return <section className="forecast panel" aria-label="Inventory early warnings">
    <div className="line"><h2>Inventory early warnings</h2>
      <span>{warnings.filter(w => !w.historical).length} recent · {warnings.filter(w => w.historical).length} historical</span></div>
    {!warnings.length && <p>{enough ? "No warning thresholds crossed in available logs." : "Insufficient history for a failure trend."}</p>}
    {warnings.map(w => <article key={w.task+w.kind} className={w.historical ? "past" : ""}>
      <strong>{w.kind} · {w.task}</strong>
      <small>{w.historical ? "Historical" : "Recent"} · {new Date(w.at).toLocaleString()}</small>
      <p>{w.evidence} {w.check}</p>
      <button disabled={disabled} onClick={e => ask(e,
        `Explain this rule-based ${w.historical ? "historical" : "recent"} warning for inventory_pipeline_demo, task ${w.task}, run ID ${w.run}, observed ${new Date(w.at).toISOString()}. ${w.kind}. ${w.evidence} Check the task logs and suggest prevention. Do not assume an active outage or take action.`
      )}>Analyze risk</button>
    </article>)}
    <details><summary>Task history and detection rules</summary>
      {history.map(row => <div className="line" key={row.task}>{row.task}
        <span>{row.total ? row.failed+" failed / "+row.total+" completed" : "No completed runs"}</span></div>)}
      <p>Up to 30 local run folders, excluding recovery runs. Only the latest attempt per task counts. Evidence older than 24 hours is historical.</p>
      <p>Repeat risk requires three failures in the last five completed runs and a failed latest outcome. Attempt three triggers a retry warning.</p>
      <p>With at least three earlier successes, flag volume below 70% of median or duration above twice the median and one second. Unfinished logs older than an hour are excluded from stall checks.</p>
    </details>
  </section>;
}
