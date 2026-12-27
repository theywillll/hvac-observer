'use strict';
const byId = id => document.getElementById(id);
const set = (id, value) => { byId(id).textContent = value; };
const time = row => new Date(row.timestamp).toLocaleTimeString();
let rows = [];

function display(s) {
  const r = s?.latest;
  const fresh = r && !s.stale && !s.error && !r.live_limited;
  const valid = fresh && Number.isFinite(r.values.bench_c) && Number.isFinite(r.values.bench_rh);
  set('temp', valid ? r.values.bench_c.toFixed(1)+' °C' : '—');
  set('fahrenheit', valid ? (r.values.bench_c*1.8+32).toFixed(1)+' °F' : '');
  set('rh', valid ? r.values.bench_rh.toFixed(1)+' %' : '—');
  set('when', r ? 'Last frame · '+time(r) : 'No sample yet');
  set('count', r ? 'Frame '+r.values.seq : '');
  if (!s || s.error) {
    set('status','Stopped');
    set('note',s?.error || 'Logger unreachable. Check the terminal window.');
  } else if (!fresh) {
    set('status', r ? 'Stale' : 'Waiting');
    set('note','Waiting for data from the Uno. Keep Serial Monitor closed.');
  } else if (!valid) {
    set('status','Sensor error');
    set('note','USB is working. Unplug USB before checking the DHT11 power, ground and D2 connections.');
  } else {
    set('status','● Recording');
    set('note','Room air at the sensor. The Uno sends a reading about every 2.5 seconds.');
  }
}

function draw() {
  const key = byId('series').value;
  const values = rows.map(r=>r.values[key]).filter(Number.isFinite);
  const chart = byId('chart');
  chart.replaceChildren();
  set('range','');
  if (!values.length) { chart.textContent='Waiting for a valid measurement.'; return; }
  const low = Math.min(...values)-1, high = Math.max(...values)+1;
  const start = Date.parse(rows[0].timestamp);
  const span = Math.max(1, Date.parse(rows.at(-1).timestamp)-start);
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns,'svg');
  svg.setAttribute('viewBox','0 0 620 220');
  chart.append(svg);
  function add(tag, attrs, text) {
    const n=document.createElementNS(ns,tag);
    for (const [k,v] of Object.entries(attrs)) n.setAttribute(k,v);
    if (text) n.textContent=text;
    svg.append(n);
  }
  for (let i=0;i<5;i++) {
    const y=16+46*i;
    add('line',{x1:52,x2:610,y1:y,y2:y,stroke:'#dde6de'});
    add('text',{x:3,y:y+4,fill:'#52716a','font-size':12},(high-(high-low)*i/4).toFixed(1));
  }
  let prev=null;
  for (const row of rows) {
    const v=row.values[key], t=Date.parse(row.timestamp);
    if (!Number.isFinite(v)) { prev=null; continue; }
    const x=52+558*(t-start)/span, y=16+184*(high-v)/(high-low);
    if (prev && t-prev.t < 5000 && row.values.seq===prev.seq+1)
      add('line',{x1:prev.x,y1:prev.y,x2:x,y2:y,stroke:'#287365','stroke-width':2});
    add('circle',{cx:x,cy:y,r:2.2,fill:'#287365'});
    prev={x,y,t,seq:row.values.seq};
  }
  set('range',time(rows[0])+' – '+time(rows.at(-1))+' · '+values.length+' valid of '+rows.length+' recent frames');
}
async function read(path,signal) {
  const response=await fetch(path,{signal});
  if (!response.ok) throw Error('Disconnected');
  return response.json();
}
async function refresh() {
  const abort=new AbortController();
  const timeout=setTimeout(()=>abort.abort(),4000);
  try {
    const [s,h]=await Promise.all(['/api/status','/api/history?limit=240'].map(path=>read(path,abort.signal)));
    rows=h;
    display(s);
    draw();
  } catch { display(null); }
  finally { clearTimeout(timeout); setTimeout(refresh,2000); }
}
byId('series').addEventListener('change',draw);
refresh();
