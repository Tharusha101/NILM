"use strict";
const $ = id => document.getElementById(id);
function element(tag, text, style) {
  const el = document.createElement(tag);
  el.textContent = text;
  if (style) el.className = style;
  return el;
}
const simulated = {
  points:Array.from({length:109}, (_,i) => ({
    x:i*600, y:Math.round(115+17*Math.sin(i*.8)+(i%11 < 4 ? 105:0)+
      (i===39 || i===74 ? 1550:0)+(i>=46 && i<52 ? 420:0)+
      (i>80 && i<99 ? 290:0)+(i>=102 ? 500:0)+(i%7)*12)
  })),
  devices:[
    {key:"1",name:"Kitchen fan",state:"Running",seconds:5620,energy:.128},
    {key:"2",name:"Refrigerator",state:"Running",seconds:24120,energy:1.216},
    {key:"3",name:"Water heater",state:"Off",seconds:1740,energy:.813},
    {key:"4",name:"Unknown",state:"Off",seconds:860,energy:.059},
    {key:"5",name:"Unknown",state:"Off",seconds:475,energy:.112}
  ],
  unknowns:[{key:"4",seconds:53400,amps:1.25},{key:"5",seconds:37680,amps:3.74}],
  hz:4000, late:0, clip:0, ignored:0, model:"Demo only"
};
let data = simulated, short = false, names = new Map(), editing = null;
const isDemo = () => data === simulated;
const fmt = x => Number(x).toLocaleString("en-US",{maximumFractionDigits:2});
const clock = seconds => [Math.floor(seconds/3600),Math.floor(seconds%3600/60)]
  .map(n=>String(n).padStart(2,"0")).join(":");
const duration = seconds => seconds < 60 ? Math.round(seconds)+" s" :
  (seconds >= 3600 ? Math.floor(seconds/3600)+" h " : "")+Math.floor(seconds%3600/60)+" min";

function chart() {
  const points = short ? data.points.slice(-24) : data.points;
  const unit = isDemo() ? "W" : "VA";
  $("all").setAttribute("aria-pressed", String(!short));
  $("recent").setAttribute("aria-pressed", String(short));
  $("heading").textContent = isDemo() ? "Power today" : "Estimated apparent power";
  $("chartNote").textContent = isDemo() ? "Simulated 10-minute readings · W" :
    "Logged samples in file order · VA at nominal 230 V · uptime h:mm";
  const peak = points.reduce((m,p)=>Math.max(m,p.y),0);
  const range = Math.max(100,Math.ceil(peak/400)*400);
  const svg = $("plot");
  svg.replaceChildren();
  function shape(tag,attrs,parent=svg) {
    const s = document.createElementNS("http://www.w3.org/2000/svg",tag);
    for (const [key,value] of Object.entries(attrs)) s.setAttribute(key,value);
    parent.append(s);
    return s;
  }
  const fill = shape("linearGradient",{id:"wash",x1:0,x2:0,y1:0,y2:1},shape("defs",{}));
  shape("stop",{offset:0,"stop-color":"#39bca0","stop-opacity":.52},fill);
  shape("stop",{offset:1,"stop-color":"#39bca0","stop-opacity":.04},fill);
  for(let j=0;j<=4;j++) {
    const y = 12+43*j;
    shape("line",{x1:60,x2:650,y1:y,y2:y,stroke:"#e1ece9","stroke-dasharray":"4 4"});
    shape("text",{x:51,y:y+4,"text-anchor":"end"}).textContent=fmt(range*(4-j)/4);
  }
  const x = j => 60+590*j/Math.max(1,points.length-1);
  const y = j => 184-172*points[j].y/range;
  // Do not connect across reboots.
  let start=0;
  for (let j=1;j<=points.length;j++) {
    if (j<points.length && points[j].generation === points[j-1].generation) continue;
    const coords=points.slice(start,j).map((_,k)=>x(start+k)+","+y(start+k)).join(" ");
    shape("polygon",{points:x(start)+",184 "+coords+" "+x(j-1)+",184",fill:"url(#wash)"});
    shape("polyline",{points:coords,fill:"none",stroke:"#087e72","stroke-width":2.7,"stroke-linejoin":"round"});
    shape("circle",{cx:x(j-1),cy:y(j-1),r:4,fill:"#087e72"});
    start=j;
  }
  const ticks=Math.min(points.length-1,4);
  for(let j=0;j<=ticks;j++){
    const k=Math.round(j*(points.length-1)/Math.max(1,ticks));
    shape("text",{x:x(k),y:211,"text-anchor":j===ticks?"end":j?"middle":"start"}).textContent=clock(points[k].x);
  }
  $("peak").textContent = "Peak  "+fmt(peak)+" "+unit;
  $("count").textContent = points.length+" readings";
}

function summary() {
  const unit=isDemo()?" W":" VA";
  const today=data.points.slice(0,-1).reduce((sum,p)=>sum+p.y/6000,0);
  const month=113.42+today;
  const bill=Energy.estimate(month,"2026-12-18",30,$("plan").value==="domestic"?Energy.tariff.id:"off");
  const values = [
    [isDemo()?"Live power":"Last apparent power",fmt(data.points.at(-1).y)+unit,isDemo()?"Simulated at 18:00":"Nominal 230 V"],
    ["Today", isDemo()?fmt(today)+" kWh":"—",isDemo()?"Since midnight":"Needs active power"],
    ["Month to date",isDemo()?fmt(month)+" kWh":"—",isDemo()?"1–18 December":"No continuous Wh"],
    ["Estimated cost",isDemo() && bill!==null ? "Rs "+fmt(bill):"—", isDemo()?
      (bill===null?"Estimate hidden":"If cycle ended at this usage"):"No billing estimate"]
  ];
  $("summary").replaceChildren();
  for (const [k,v,note] of values) {
    const box=element("div","","metric");
    box.append(element("p",k),element("strong",v),element("p",note));
    $("summary").append(box);
  }
}

function rename(key) {
  editing=key;
  $("name").value=names.get(key)||"";
  $("naming").returnValue="";
  $("naming").showModal();
  $("name").focus();
}

function render() {
  $("demo").hidden=isDemo();
  $("cost").hidden=!isDemo();
  $("source").textContent=isDemo()?"SIMULATED READINGS":"RECORDED DATA · CURRENT ONLY";
  $("context").textContent=isDemo()?"18 December 2026 · Colombo · Example household":"Device log replay · Time shown since boot";
  $("link").textContent=isDemo()?"Offline demo":"Replay · No live connection";
  $("tariff").textContent="Effective 11 May 2026 · Checked 18 Dec 2026";
  summary();
  chart();
  $("devices").replaceChildren();
  $("unit").textContent=isDemo()?"Today · kWh":"Estimated VAh";
  $("applianceNote").textContent=isDemo()?"Simulated allocation · Other loads excluded":"Session totals from tracker · Nominal voltage";
  $("running").textContent=data.devices.filter(d=>d.state==="Running").length+" running";
  for(const d of data.devices) {
    const tr=element("tr","");
    const title=element("td","");
    const btn=element("button",names.get(d.key)||d.name);
    btn.addEventListener("click",()=>rename(d.key));
    btn.title="Edit display name";
    title.append(btn);
    const state=element("td","");
    state.append(element("span",d.state,"state"+(d.state==="Running"?" active":"")));
    tr.append(title,state,element("td",duration(d.seconds)),element("td",d.energy.toFixed(3)));
    $("devices").append(tr);
  }
  if (!data.devices.length) $("applianceNote").textContent="No device records in this capture.";
  $("unknown").replaceChildren();
  for(const u of data.unknowns) {
    const row=element("div","","row");
    const details=element("div",names.get(u.key)||"Unknown load");
    details.append(element("p",clock(u.seconds)+(u.amps===null?"":" · "+fmt(u.amps)+" A")));
    if(u.reason) details.append(element("p",u.reason.replaceAll("_"," ")));
    const b=element("button",names.has(u.key)?"Edit":"Name");
    b.onclick=()=>rename(u.key);
    row.append(details,b);
    $("unknown").append(row);
  }
  if (!data.unknowns.length) $("unknown").append(element("p","No unknown ON events."));
  $("health").replaceChildren();
  for (const [k,v] of [["Sample rate",data.hz===null?"Unavailable":fmt(data.hz)+" Hz"],
      ["Late ticks / clips",data.late+" / "+data.clip],["Calibration",isDemo()?"Simulated":"Unverified"],
      ["Last model",data.model||"Unavailable"],["Learning","Off"]]) {
    const r=element("div","","row");
    r.append(element("span",k),element("strong",v));
    $("health").append(r);
  }
  $("warning").textContent=(data.late||data.clip?"Check timing or clipping. ":"")+
     (data.ignored?data.ignored+" invalid records skipped. ":"")+
     (data.unknowns.length?data.unknowns.length+" unknown events.":"No current alerts.");
}
$("naming").addEventListener("close",()=>{
  if ($("naming").returnValue==="save" && $("name").value.trim()) {
    names.set(editing,$("name").value.trim());
    render();
  }
});
$("open").onclick=()=>$("file").click();
$("file").onchange=async e=>{
  const f=e.target.files[0];
  if (!f) return;
  try {
    if (f.size>8*1024*1024) throw Error("Select a single session up to 8 MiB.");
    data=Energy.parse(await f.text());
    $("error").textContent="";
    short=false;
    names.clear();
    render();
  } catch (err) { $("error").textContent=err.message; }
  e.target.value="";
};
$("demo").onclick=()=>{data=simulated;short=false;names.clear();$("error").textContent="";render();};
$("plan").onchange=summary;
$("all").onclick=()=>{short=false;chart();};
$("recent").onclick=()=>{short=true;chart();};
render();
