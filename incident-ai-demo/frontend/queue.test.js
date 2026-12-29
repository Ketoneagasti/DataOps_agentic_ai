import test from "node:test";
import assert from "node:assert/strict";
import {snapshot} from "./queue.js";

test("restrict queue fields, normalize references and flag truncated lists", () => {
  const data = snapshot(Array.from({length:101}, (_,i) => ({
    number:"INC"+i, assigned_to:{display_value:"Team"}, work_notes:"private"
  })));
  assert.equal(data.incidents.length,100);
  assert.equal(data.limited,true);
  assert.equal(data.incidents[0].assigned_to,"Team");
  assert.equal(data.incidents[0].work_notes,undefined);
  assert.equal(snapshot([]).limited,false);
  assert.throws(()=>snapshot([{number:"bad"}]));
});
