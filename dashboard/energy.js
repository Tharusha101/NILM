// Shared by the standalone browser demo and the Node tests. No network calls.
"use strict";
const Energy = (() => {
  // LECO domestic D-1, 30-day incremental energy + applicable fixed charge only.
  const tariff = Object.freeze({
    id: "LK-LECO-D1-2026-05-11", effective: "2026-05-11", checked: "2026-12-18",
    source: "https://www.leco.lk/pages_e.php?id=86-2",
    continuation: "https://www.pucsl.gov.lk/press-release-2026-11-10/"
  });

  function estimate(kwh, date, days, plan) {
    if (!Number.isFinite(kwh) || kwh < 0 || days !== 30 || plan !== tariff.id ||
        typeof date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
        !Number.isFinite(Date.parse(date)) || new Date(date).toISOString().slice(0,10) !== date ||
        date < tariff.effective || date > tariff.checked) return null;
    if (kwh <= 30) return kwh*5+80;
    if (kwh <= 60) return 150+(kwh-30)*9+210;
    if (kwh <= 90) return 840+(kwh-60)*20+400;
    if (kwh <= 120) return 1440+(kwh-90)*28+1000;
    if (kwh <= 180) return 2280+(kwh-120)*44+1500;
    return 5850+(kwh-180)*100+2500;
  }

  function parse(text) {
    const points = [], devices = new Map(), unknowns = [];
    let generation = 0, ignored = 0, late = 0, clip = 0, last = null, model = "";
    const valid = x => Number.isFinite(x) && x >= 0;
    const name = x => typeof x === "string" ? x.slice(0,48) : "Unknown";
    for (const line of text.split(/\r?\n/)) {
      const start = line.indexOf("{");
      if (start < 0) continue;
      let j;
      try { j = JSON.parse(line.slice(start)); } catch { ignored++; continue; }
      if (!valid(j.t_ms)) { ignored++; continue; }
      if (typeof j.model === "string") model = name(j.model);
      if (j.type === "boot") {
        generation++;
        for (const d of devices.values()) if (d.state === "Running") d.state = "Interrupted";
      }
      const id = n => generation + "/" + n;
      if (j.type === "event" && j.dir === "on" && j.label === "unknown") {
        unknowns.push({key:id(j.device_id ?? "event-"+j.event), seconds:j.t_ms/1000,
                       reason:name(j.reason), amps:valid(j.device_a) ? j.device_a : null});
      }
      if (j.type === "device_off" && valid(j.device_id) && valid(j.energy_vah) && valid(j.duration_s)) {
        devices.set(id(j.device_id), {name:name(j.label), state:"Off", key:id(j.device_id),
                    seconds:j.duration_s, energy:j.energy_vah});
      }
      if (j.type !== "status") continue;
      if (!valid(j.now_a) || !Array.isArray(j.running)) { ignored++; continue; }
      last = j;
      late += valid(j.late) ? j.late : 0;
      clip += valid(j.clipped) ? j.clipped : 0;
      points.push({x:j.t_ms/1000, y:j.now_a*230, generation});
      for (const d of devices.values()) if (d.state === "Running") d.state = "Unconfirmed";
      for (const d of j.running) {
        if (!d || !valid(d.device_id) || !valid(d.energy_vah) || !valid(d.on_for_s)) {
          ignored++; continue;
        }
        devices.set(id(d.device_id), {name:name(d.label), key:id(d.device_id),
                    state:"Running", seconds:d.on_for_s, energy:d.energy_vah});
      }
    }
    if (!last) throw Error("No valid NILM status records in this file.");
    return {points, devices:Array.from(devices.values()).reverse(), unknowns, late, clip, ignored,
            model, hz:valid(last.sample_rate_hz) ? last.sample_rate_hz : null};
  }
  return {tariff, estimate, parse};
})();
if (typeof module !== "undefined") module.exports = Energy;
