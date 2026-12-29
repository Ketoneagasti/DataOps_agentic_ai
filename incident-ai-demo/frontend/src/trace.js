export function traceReducer(trace, event) {
  const {type, at, agent, tool, state, id} = event;
  if (type === "reset") return null;
  if (type === "begin") return {start:at, steps:[], agents:[]};
  if (!trace || trace.end != null) return trace;
  if (type === "finish") return {...trace, end:at, failed:event.failed,
    steps:trace.steps.map(s => s.state === "Started" ? {...s,state:"Unconfirmed"} : s)};
  const steps = trace.steps.slice();
  const index = state === "Started" ? -1 : steps.findIndex(s =>
    s.state === "Started" && s.tool === tool &&
    (id && s.id ? id === s.id : !agent || !s.agent || agent === s.agent || agent === "user"));
  const author = steps[index]?.agent || (agent === "user" ? undefined : agent);
  const agents = author && !trace.agents.includes(author) ? [...trace.agents, author] : trace.agents;
  if (index >= 0) steps[index] = {...steps[index], state, end:at};
  else steps.push({agent:author, tool, id, state, at});
  return {...trace, agents, steps};
}
