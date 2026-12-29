import test from "node:test";
import assert from "node:assert/strict";
import { mkdtemp, mkdir, writeFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { scanFailures } from "./monitor.js";

test("show one failure per task and clear after retry", async t => {
  const base = await mkdtemp(join(tmpdir(), "inventory-test-"));
  t.after(() => rm(base, { recursive: true }));
  const dir = join(base, "run_id=manual__10\uf03a30", "task_id=load_inventory");
  await mkdir(dir, { recursive: true });
  const time = "2026-12-07T10:30:00Z";
  const line = event => JSON.stringify({ event, timestamp: time }) + "\n";
  await writeFile(join(dir, "attempt=2.log"),
    line("Task failed with exception") + line("Task instance in failure state"));
  assert.deepEqual(await scanFailures(base), [
    { run: "manual__10:30", task: "load_inventory", time, attempt: "2" },
  ]);
  await writeFile(join(dir, "attempt=10.log"), line("Success"));
  assert.deepEqual(await scanFailures(base), []);
});

import { predict } from "./monitor.js";
const now = Date.parse("2026-12-28T09:00:00Z");
const sample = (i, state="success") => ({
  run:"manual__"+i, task:"extract_inventory", state, records:100, attempt:"1",
  start:now-i*60000-2000, time:new Date(now-i*60000).toISOString()
});
test("repeat risk is historical after a day and clears on success", () => {
  const runs = [1,2,3].map(i=>sample(i,"failed"));
  const result = predict([...runs,{...sample(0),run:"heal__a"}],now+90000000);
  assert.equal(result.warnings[0].historical,true);
  assert.equal(result.history[0].total,3);
  assert.equal(predict([...runs,sample(0)],now).warnings.length,0);
  assert.equal(predict(runs.slice(1),now).warnings.length,0);
});
test("slow, low volume and retries are independent signals", () => {
  const prior = [1,2,3].map(i=>sample(i));
  const last = {...sample(0),records:69,attempt:"3",start:now-5000};
  assert.deepEqual(predict([...prior,last],now).warnings.map(w=>w.kind),
    ["Repeated retries","Low inventory volume","Slow execution"]);
  assert.equal(predict([...prior.slice(1),last],now).warnings.length,1);
});
test("unfinished tasks can warn before failure but abandoned logs age out", () => {
  const runs = [...[1,2,3].map(i=>sample(i)),{task:"extract_inventory",run:"live",start:now-6000}];
  assert.equal(predict(runs,now).warnings[0].kind,"Possible stall");
  assert.equal(predict(runs,now+3600000).warnings.length,0);
});
