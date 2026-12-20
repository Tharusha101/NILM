const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const {estimate,tariff,parse} = require("./energy");

test("D1 boundaries change both base energy and fixed tier", () => {
  for (const [k,bill] of [[0,80],[30,230],[31,369],[60,630],[61,1260],[90,1840],[91,2468],
                         [120,3280],[121,3824],[180,6420],[181,8450]]) {
    assert.equal(estimate(k,tariff.checked,30,tariff.id),bill);
  }
});
test("disable costs outside confirmed scope", () => {
  for (const x of [NaN,Infinity,-1,null]) assert.equal(estimate(x,tariff.checked,30,tariff.id),null);
  for (const t of ["2026-05-10","2027-01-01","2026-09-31",""]) assert.equal(estimate(55,t,30,tariff.id),null);
  assert.equal(estimate(12,tariff.checked,31,tariff.id), null);
  assert.equal(estimate(12,tariff.checked,30,"other"), null);
});
test("replay real current log with no active energy fields", () => {
  const s = parse(fs.readFileSync(path.join(__dirname,"../data/local/logs/viewer_20260927_101731.log"),"utf8"));
  assert.ok(s.points.length > 20 && s.devices.length && s.unknowns.length);
  assert.ok(s.model.includes("10ac6b"));
  assert.equal(s.wh,undefined);
});
test("corrupt lines, restarts and truncated logs", () => {
  const status = {type:"status",t_ms:2,now_a:1,running:[{device_id:1,energy_vah:2,on_for_s:3}]};
  const s = parse("{broken\n"+[status,{type:"boot",t_ms:0},status].map(x=>JSON.stringify(x)).join("\n"));
  assert.equal(s.ignored,1);
  assert.equal(s.devices.length,2);
  assert.equal(s.points[0].y,230);
  assert.throws(()=>parse("no data"));
});
