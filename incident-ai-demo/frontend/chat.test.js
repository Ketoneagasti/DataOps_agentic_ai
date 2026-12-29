import test from "node:test";
import assert from "node:assert/strict";
import { readFinalReply } from "./src/chat.js";

const event = (text, extra = {}) =>
  "data: " + JSON.stringify({ content: { parts: [{ text }] }, ...extra }) + "\r\n\r\n";

test("only the final completed answer survives a multi-agent turn", async () => {
  const data = event("8 incidents", { author: "servicenow_specialist" }) +
    event("8 DB timeouts", { author: "dataops_incident_orchestrator" }) +
    event("partial", { partial: true }) +
    event("", { content: { parts: [{ thought: true, text: "internal" }] } });
  const stream = new ReadableStream({
    start(controller) {
      for (const byte of new TextEncoder().encode(data)) controller.enqueue(Uint8Array.of(byte));
      controller.close();
    },
  });
  assert.equal(await readFinalReply(stream), "8 DB timeouts");
});

test("a single answer is preserved", async () => {
  assert.equal(await readFinalReply(new Response(event("Hello")).body), "Hello");
});

test("a failed turn does not present intermediate findings as final", async () => {
  const body = new Response(event("draft") + 'data: {"error_message":"lookup failed"}\n\n').body;
  await assert.rejects(readFinalReply(body), /lookup failed/);
});


test("the tool preview takes precedence over generated text", async () => {
  const preview = { action: "update", number: "INC123", changes: { assigned_to: "Sam" }, command: "confirm update INC123 abc" };
  const tool = { name: "preview_incident_change", response: { preview } };
  const body = new Response(event("", { content: { parts: [{ functionResponse: tool }] } }) + event("draft")).body;
  assert.deepEqual(await readFinalReply(body), { preview });
});

test("recovery approval survives specialist handoff", async () => {
  const preview = { action: "recovery", number: "manual__1", changes: {}, command: "confirm recovery manual__1 abc" };
  const tool = { name: "preview_recovery", response: { preview } };
  const body = new Response(event("", { content: { parts: [{ function_response: tool }] } }) + event("draft")).body;
  assert.deepEqual(await readFinalReply(body), { preview });
});

test("agent activity exposes tool names and states only", async () => {
  const parts = [{functionCall:{name:"lookup",args:{secret:"private"}}},
    {functionResponse:{name:"lookup",response:{error:"failed"}}}];
  const events = [];
  await readFinalReply(new Response(event("",{author:"agent",content:{parts}})+event("done")).body,
    (...args) => events.push(args));
  assert.deepEqual(events,[["agent","lookup","Started",undefined],["agent","lookup","Error",undefined]]);
});

test("impact evidence survives the specialist handoff", async () => {
  const impact = {nodes:[{task:"load_inventory",state:"failed"}], consumers:[], downstream_at_risk:[]};
  const tool = {name:"analyze_impact",response:impact};
  const body = new Response(event("",{content:{parts:[{functionResponse:tool}]}})+event("Summary")).body;
  assert.deepEqual(await readFinalReply(body),{impact,text:"Summary"});
});
import {traceReducer} from "./src/trace.js";

test("parallel tool responses retain their caller and match by ID", () => {
  const trace = [
    {type:"begin",at:100},
    {agent:"a",tool:"lookup",id:"1",at:110,state:"Started"},
    {agent:"b",tool:"lookup",id:"2",at:120,state:"Started"},
    {agent:"user",tool:"lookup",id:"2",at:160,state:"Error"},
    {type:"finish",at:200,failed:true}
  ].reduce(traceReducer,null);
  assert.deepEqual(trace.agents,["a","b"]);
  assert.equal(trace.steps[0].state,"Unconfirmed");
  assert.equal(trace.steps[1].end,160);
  assert.equal(trace.steps[1].agent,"b");
  assert.equal(trace.failed,true);
  assert.equal(traceReducer(trace,{type:"reset"}),null);
});

test("stream announces running call before final answer", async () => {
  let controller;
  const stream = new ReadableStream({start(c){controller=c}});
  const events = [];
  let ready;
  const seen = new Promise(resolve=>{ready=resolve});
  const reply = readFinalReply(stream,(...args)=>{events.push(args);ready()});
  const send = chunk => controller.enqueue(new TextEncoder().encode(chunk));
  send(event("",{author:"agent",content:{parts:[{function_call:{name:"fetch",id:"1"}}]}}));
  await seen;
  assert.deepEqual(events,[["agent","fetch","Started","1"]]);
  send(event("",{author:"agent",content:{parts:[{function_response:{id:"1",name:"fetch",response:{status:"error"}}}]}}));
  send(event("done",{author:"root"}));
  controller.close();
  assert.equal(await reply,"done");
  assert.equal(events[1][2],"Error");
  assert.deepEqual(events[2],["root","reply","Received"]);
});
