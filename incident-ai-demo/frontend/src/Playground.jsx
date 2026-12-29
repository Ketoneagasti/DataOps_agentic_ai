import Icon from "./Icon.jsx";
import {createPortal} from "react-dom";
import {useRef,useState} from "react";
import {scenarios,simulate,runSuite} from "./simulation.js";

export default function Playground() {
  const modal=useRef(null);
  const [scenario,setScenario]=useState(scenarios[0]);
  const [runs,setRuns]=useState([]);
  const [repair,setRepair]=useState("");
  const [suite,setSuite]=useState([]);
  const latest=runs.at(-1);
  function reset(next=scenario) {
    setScenario(next);
    setRepair("");
    setRuns([]);
    setSuite([]);
  }
  function run(action="") {
    setRuns(old=>[...old,{...simulate(scenario.id,action),action}]);
    setSuite([]);
  }
  return <>
    <button className="launch" onClick={()=>modal.current.showModal()}><Icon name="flask"/>Simulation playground</button>
    {createPortal(<dialog className="lab" ref={modal} aria-label="Incident simulation playground">
      <div className="line"><h2>Incident simulation playground</h2>
        <button onClick={()=>modal.current.close()}>Close</button></div>
      <p>Practice on sample inventory data. Live tickets, pipelines and notifications stay untouched.</p>
      <div className="controls">
        <label>Scenario <select value={scenario.id} onChange={e=>reset(scenarios.find(s=>s.id===e.target.value))}>
          {scenarios.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}
        </select></label>
        <button onClick={()=>run()}>Run simulation</button>
        <button onClick={()=>setSuite(runSuite())}>Test all scenarios</button>
        <button onClick={()=>reset()}><Icon name="refresh"/>Reset</button>
      </div>
      {suite.length>0 && <section className="suite" role="status">
        <strong>{suite.filter(s=>s.passed).length} / {suite.length} checks passed</strong>
        <p>Checks the failed step, downstream count, warning type and recovery outcome.</p>
        {suite.map(s=><div key={s.name}>{s.passed?"Pass":"Fail"} · {s.name}</div>)}
      </section>}
      <div className="path">{(latest?.steps || ["extract","transform","load","validate"].map(task=>({task,state:"Ready"}))).map(step=>
        <div className={step.state} key={step.task}><strong>{step.task.split("_")[0]}</strong>{step.state}</div>)}</div>
      {!latest ? <p>Run a scenario to inspect evidence and test a repair, or run the full test suite.</p> :
      <>
        <h3 role="status">{latest.error || "Validation passed · 100 unique inventory records"}</h3>
        <p>{latest.downstream.length} blocked tasks · {latest.error?"Inventory release held":"Ready for release in simulation"}</p>
        <h3>Early warnings</h3>
        {latest.warnings.length===0 && <p>No thresholds crossed in the simulated history.</p>}
        {latest.warnings.map(w=><p key={w.kind}><b>{w.kind}</b> · {w.task} · {w.evidence}</p>)}
        {latest.error && <div className="controls">
          <label>Repair <select value={repair} onChange={e=>setRepair(e.target.value)}>
            <option value="">Retry unchanged</option>
            {scenarios.filter(s=>s.fix).map(s=><option key={s.id} value={s.id}>{s.fix}</option>)}
          </select></label>
          <button onClick={()=>run(repair)}>Test repair</button>
        </div>}
        <h3>Run history</h3>
        {runs.map((r,i)=><details key={i}>
          <summary>#{i+1} · {scenarios.find(s=>s.id===r.action)?.fix || "Original conditions"} · {r.validated?"Passed":"Failed"}</summary>
          {r.steps.map(s=><div key={s.task}>{s.task} · {s.state} {s.detail}</div>)}
        </details>)}
      </>}
    </dialog>,document.body)}
  </>;
}
