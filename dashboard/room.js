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
  const b = fresh ? r.bench : null;
  const tempOk = Number.isFinite(b?.ntc_c);
  const gap = b?.dht_minus_ntc_c;
  set('ntc',tempOk ? b.ntc_c.toFixed(1)+' °C' : '—');
  set('delta',Number.isFinite(gap) ? gap.toFixed(1)+' °C' : '—');
  const issues = {near_ground:'Near ground. Check the 10 kΩ resistor and A0.',
    near_5v:'Near 5V. Check the thermistor and ground.',
    outside_model:'Outside the bench range. Check wiring and resistor values.'};
  const count = fresh ? r.values.bench_adc : null;
  set('analog', count == null ? (fresh ? 'DHT11 only. Upload UnoPair to add A0.' : 'No fresh A0 reading.')
      : 'A0 · '+count+' / 1023 · '+(tempOk ? (b.ntc_ohm/1000).toFixed(2)+' kΩ' : issues[b?.ntc_status] || 'No estimate'));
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
    set('status',count!=null && !tempOk ? 'Check A0' : '● Recording');
    set('note','Room air at the sensor. The Uno sends a reading about every 2.5 seconds.');
  }
}

function draw() {
  const key = byId('series').value;
  const fields = key==='pair' ? ['bench_c','ntc_c'] : [key];
  const colors = ['#287365','#b85424'];
  const readValue = (row,field) => row.values[field] ?? row.bench?.[field];
  const values = rows.flatMap(r=>fields.map(field=>readValue(r,field))).filter(Number.isFinite);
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
  fields.forEach((field,index)=>{
    let prev=null;
    const color=colors[index];
    for (const row of rows) {
      const v=readValue(row,field), t=Date.parse(row.timestamp);
      if (!Number.isFinite(v)) { prev=null; continue; }
      const x=52+558*(t-start)/span, y=16+184*(high-v)/(high-low);
      if (prev && t-prev.t < 5500 && row.values.seq===prev.seq+1)
        add('line',{x1:prev.x,y1:prev.y,x2:x,y2:y,stroke:color,'stroke-width':2});
      add('circle',{cx:x,cy:y,r:2.2,fill:color});
      prev={x,y,t,seq:row.values.seq};
    }
    if (key==='pair') add('text',{x:52+index*105,y:217,fill:color,'font-size':13},
      index===0?'● DHT11':'● Thermistor estimate');
  });
  const complete=rows.filter(r=>fields.every(field=>Number.isFinite(readValue(r,field)))).length;
  set('range',time(rows[0])+' – '+time(rows.at(-1))+' · '+complete+' of '+rows.length+
    (key==='pair'?' frames with both readings':' valid readings'));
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
