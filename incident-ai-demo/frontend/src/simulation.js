import {predict} from "./predict.js";

export const scenarios = [
  {id:"db", name:"Database timeout", fix:"Restore database connectivity", task:2, signal:"Repeated retries"},
  {id:"file", name:"Missing CSV", fix:"Restore the input file", task:0, signal:"Repeat failure risk"},
  {id:"schema", name:"Schema mismatch", fix:"Map item_id to product_id", task:1},
  {id:"code", name:"Python exception", fix:"Roll back the transform", task:1},
  {id:"api", name:"API timeout", fix:"Restore API response time", task:0, signal:"Slow execution"},
  {id:"duplicate", name:"Duplicate records", fix:"Deduplicate by product_id", task:3},
  {id:"volume", name:"Partial delivery", fix:"Fetch the complete batch", task:3, signal:"Low inventory volume"},
  {id:"upstream", name:"Upstream outage", fix:"Recover the source feed", task:0, signal:"Repeat failure risk"},
  {id:"healthy", name:"Healthy control", task:-1}
];
export const tasks = ["extract_inventory","transform_inventory","load_inventory","validate_inventory"];

export function simulate(id, repair="", now=Date.now()) {
  const fault = repair === id ? "" : id;
  let rows = Array.from({length:fault==="volume" ? 35 : 100}, (_,i) =>
    id==="schema" ? {item_id:i} : {product_id:i});
  if (id==="duplicate") rows.push({...rows[0]});
  if (repair==="duplicate") rows = [...new Map(rows.map(row=>[row.product_id,row])).values()];
  const steps = [];
  const observations = [];
  const downstream = [];
  let error, loaded = [];
  for (const [i,task] of tasks.entries()) {
    if (error) {
      downstream.push(task);
      steps.push({task,state:"Blocked"});
      continue;
    }
    if (i===0) {
      if (fault==="file") error="FileNotFoundError: inventory.csv";
      if (fault==="api") error="HTTP 504 after 12 seconds";
      if (fault==="upstream") error="Source feed unavailable for inventory and stock reporting";
    }
    if (i===1) {
      if (repair==="schema") rows = rows.map(row=>({product_id:row.product_id ?? row.item_id}));
      if (rows.some(row=>row.product_id==null)) error="KeyError: product_id (received item_id)";
      if (fault==="code") error="TypeError: cannot multiply quantity by None";
    }
    if (i===2) {
      if (fault==="db") error="DB_CONN_TIMEOUT after three attempts";
      else loaded = rows.slice();
    }
    if (i===3) {
      if (new Set(loaded.map(r=>r.product_id)).size !== loaded.length) error="Duplicate product_id detected";
      else if (loaded.length!==100) error="Expected 100 records, received "+loaded.length;
    }
    steps.push({task,state:error?"Failed":"Passed",detail:error || rows.length+" records"});
    const repeat = error && ["upstream","file"].includes(fault);
    for (let n=5;n>=0;n--) {
      const end = now-n*60000;
      const failed = error && (n===0 || (repeat && n<=2));
      observations.push({task,run:"SIM-"+n,time:new Date(end).toISOString(),
        state:failed?"failed":"success",attempt:failed && fault==="db" ? 3 : 1,
        start:end-(failed && fault==="api"?12000:1000),
        records:i===0 && !failed ? (n===0 ? rows.length : 100) : undefined});
    }
  }
  return {steps,downstream,error,validated:!error, warnings:predict(observations,now).warnings};
}

export function runSuite() {
  return scenarios.map(s => {
    const result=simulate(s.id);
    const failedAt=result.steps.findIndex(step=>step.state==="Failed");
    const passed=failedAt===s.task && result.warnings.map(w=>w.kind).join() === (s.signal || "") &&
      result.downstream.length===(s.task<0?0:3-s.task) && simulate(s.id,s.fix?s.id:"").validated;
    return {name:s.name,passed};
  });
}
