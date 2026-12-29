import test from "node:test";
import assert from "node:assert/strict";
import {simulate,scenarios,runSuite} from "./src/simulation.js";

test("all nine scenarios match expected outcomes",()=>{
  assert.equal(runSuite().length,9);
  assert.deepEqual(runSuite().filter(s=>!s.passed),[]);
});
test("wrong repairs and unchanged retries never pass",()=>{
  for(const s of scenarios.filter(s=>s.fix)){
    assert.equal(simulate(s.id).validated,false);
    for(const other of scenarios.filter(o=>o.id!==s.id && o.fix))
      assert.equal(simulate(s.id,other.id).validated,false);
    assert.equal(simulate(s.id,s.id).validated,true);
  }
});
test("volume warning and validation failure remain distinct",()=>{
  const run=simulate("volume");
  assert.equal(run.warnings[0].task,"extract_inventory");
  assert.equal(run.steps[3].state,"Failed");
  assert.match(run.error,/35/);
  assert.equal(simulate("healthy").warnings.length,0);
});
