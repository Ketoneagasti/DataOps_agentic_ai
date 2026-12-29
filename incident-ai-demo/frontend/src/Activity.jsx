import {useEffect, useRef, useState} from "react";

const names = {
  dataops_incident_orchestrator:"Orchestrator", servicenow_specialist:"ServiceNow",
  airflow_pipeline_specialist:"Airflow", github_change_specialist:"GitHub",
  self_healing_specialist:"Recovery", runbook_specialist:"Runbook", impact_specialist:"Impact"
};
const label = agent => names[agent] || agent?.replaceAll("_"," ") || "Agent";
const elapsed = ms => (Math.max(0,ms)/1000).toFixed(1)+"s";

export default function Activity({trace}) {
  const [now,setNow] = useState(Date.now);
  const [expanded,setExpanded] = useState(true);
  const list = useRef(null);
  const live = trace.end == null;
  useEffect(() => {
    if (!live) return;
    const timer = setInterval(() => setNow(Date.now()),250);
    return () => clearInterval(timer);
  },[live]);
  useEffect(() => {
    if (live && list.current) list.current.scrollTop = list.current.scrollHeight;
  },[trace.steps,live,expanded]);
  const errors = trace.steps.filter(s => s.state==="Error").length;
  const pending = trace.steps.filter(s => s.state==="Started").length;
  const missing = trace.steps.filter(s => s.state==="Unconfirmed").length;
  const title = trace.failed ? "Interrupted" : live ? "Live" : "Finished";
  return <section className="trace" aria-label="Agent activity">
    <button className="trace-head" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
      <strong>Agent activity {expanded ? "⌃":"⌄"}</strong>
      <span role="status">{title} · {elapsed((trace.end ?? now)-trace.start)}
        {pending > 0 && " · "+pending+" running"}
        {errors > 0 && " · "+errors+" errors"}
        {missing > 0 && " · "+missing+" unconfirmed"}
      </span>
    </button>
    {expanded && <>
      <div className="participants">{trace.agents.map(a => <span key={a}>{label(a)}</span>)}</div>
      <div ref={list} className="trace-list" tabIndex={0}>
        {!trace.steps.length && (live ? "Waiting for agent events…" : "No agent events received.")}
        {trace.steps.map((s,i) => <div key={i} className={"trace-step "+s.state}>
          <div><b>{label(s.agent)}</b> · {s.tool.replaceAll("_"," ")}</div>
          <span>{s.state==="Started" ? "Running" : s.state}
            {(s.end!=null || s.state==="Started") && " · "+elapsed((s.end ?? now)-s.at)}</span>
        </div>)}
      </div>
      <small>Latest request · Timed from browser events</small>
    </>}
  </section>;
}
