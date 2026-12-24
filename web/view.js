"use strict";
const el = id => document.getElementById(id);
const clock = t => new Date(1000*t).toLocaleTimeString('en-GB');
const date = t => new Date(t*1000).toLocaleString(undefined, {
  day:'numeric', month:'short', hour:'2-digit', minute:'2-digit', second:'2-digit'
});
const now = () => Date.now()/1000;
let model, visible = [], range = 300;
const team = location.protocol === 'https:' && document.body.dataset.view === 'team';

function isStale(last) {
  return !last || now()-last.t>(team?35:3);
}

function notice(message) {
  el('notice').textContent = message;
  el('notice').hidden = !message;
}

function pairs(id, data) {
  el(id).replaceChildren();
  for (const [k,v] of Object.entries(data)) {
    const label = document.createElement('dt'), value = document.createElement('dd');
    label.textContent = k;
    value.textContent = v;
    el(id).append(label,value);
  }
}

function incidents() {
  const history = location.hash === '#history';
  el('monitor').hidden = history;
  el('heading').textContent = history ? 'Incident history' : 'Sensor monitor';
  el('eventTitle').textContent = history ? 'Recorded incidents' : 'Recent incidents';
  el('filter').hidden = !history;
  el('seeAll').hidden = history;
  document.querySelectorAll('nav a').forEach(a=>{
    if ((a.hash === '#history') === history) a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  });
  const rows = document.createDocumentFragment();
  for (const e of history ? model.events : model.events.slice(0,4)) {
    const state = e.end == null ? 'Active' : 'Resolved';
    if (history && el('filter').selectedIndex && el('filter').value !== state) continue;
    const row = document.createElement('tr');
    for (const text of [date(e.start),e.reason,e.peak,state,e.mail]) {
      const col = document.createElement('td');
      if (text === state) {
        const span = document.createElement('span');
        span.textContent = state;
        span.className = 'pill';
        if (state === 'Active') {
          span.style.background = 'var(--color-bad-soft)';
          span.style.color = 'var(--color-bad)';
        } else span.title = 'Resolved ' + date(e.end);
        col.append(span);
      } else col.textContent = text;
      row.append(col);
    }
    rows.append(row);
  }
  el('noevents').hidden = rows.childElementCount > 0;
  el('entries').replaceChildren(rows);
}

function paint() {
  if (!model || el('monitor').hidden) return;
  const svg=el('chart'), w=svg.clientWidth, h=svg.clientHeight;
  const last=model.samples.at(-1);
  el('empty').hidden=!!last;
  if (!last || w<100) {svg.replaceChildren(); return;}
  const start=last.t-range;
  visible=model.samples.filter(p=>p.t>=start);
  const tick=Math.max(50,Math.ceil(Math.max(model.limit||0,...visible.map(p=>p.high??p.value))/180)*50);
  const y=v=>h-28-(h-42)*v/(4*tick);
  const x=t=>42+(w-54)*(t-start)/range;
  let markup='';
  for (let j=0;j<=4;j++) {
    const row=y(j*tick);
    markup+='<path stroke="var(--color-rule)" d="M42 '+row+'H'+(w-12)+'"/>'+
      '<text x="32" text-anchor="end" y="'+(row+4)+'">'+(j*tick)+'</text>';
  }
  const ticks=w<480?2:5;
  for(let i=0;i<=ticks;i++) {
    const t=start+range*i/ticks;
    markup+='<text text-anchor="'+(i===0?'start':i===ticks?'end':'middle')+
      '" x="'+x(t)+'" y="'+(h-4)+'">'+clock(t)+'</text>';
  }
  if(model.limit) markup+='<path stroke="var(--color-accent)" stroke-dasharray="6 5" d="M42 '+y(model.limit)+'H'+(w-12)+'"/>';
  let line='', previous;
  for(const point of visible) {
    const px=x(point.t);
    const gap=!previous || point.gap || point.t-previous.t>(team?16:2.5);
    line+=(gap?'M':'L')+px+' '+y(point.value);
    if(team) markup+='<path stroke="var(--color-cool)" stroke-width="3" d="M'+px+' '+y(point.low)+'V'+y(point.high)+'"/>';
    if(gap) markup+='<circle cx="'+px+'" cy="'+y(point.value)+'" r="2" fill="var(--color-cool)"/>';
    previous=point;
  }
  svg.innerHTML='<g font-size="11" fill="var(--color-muted)">'+markup+'</g>'+
    '<path d="'+line+'" stroke="var(--color-cool)" stroke-linejoin="round" stroke-width="2.2" fill="none"/>'+
    '<circle cx="'+x(last.t)+'" cy="'+y(last.value)+'" r="4" fill="var(--color-cool)"/>';
}

function render(data) {
  model=data;
  const last=data.samples.at(-1), stale=isStale(last) || data.disconnected;
  const active=data.events.some(e=>e.end==null);
  el('value').textContent=last?.value??'—';
  el('state').textContent=stale ? (last?'Stale':'Waiting') : !data.ready?'Alerts off':active?'Active alert':'Monitoring';
  el('state').className=stale||!data.ready?'idle':active?'alert':'good';
  el('updated').textContent=last?'Last reading '+date(last.t):'';
  el('limitKey').textContent=data.limit?'Limit '+data.limit:'';
  pairs('status',{'USB input':data.usb,'Cloud sync':data.sync,'Email':data.email,'Sampling':team?'10 s summaries':'1 second'});
  pairs('limits',{'Upper limit':data.limit??'Not set','Spike increase':data.jump?'+'+data.jump:'Not set'});
  el('export').disabled=!last;
  el('empty').textContent='Waiting for readings';
  incidents();
  paint();
}

function csv() {
  const rows=team?['timestamp_utc,last,min,max,count,gap']:['timestamp_utc,raw_adc,gap'];
  for (const s of model.samples) rows.push([new Date(s.t*1000).toISOString(),s.value,
    ...(team?[s.low,s.high,s.n]:[]),Number(s.gap||0)].join(','));
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([rows.join('\r\n')],{type:'text/csv'}));
  link.download=team?'oxylog-summary.csv':'oxylog-sample.csv';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),5000);
}
el('export').onclick=csv;
el('filter').onchange=incidents;
el('plot').onpointermove=event=>{
  if(!visible.length)return;
  const w=el('plot').clientWidth, x=event.clientX-el('plot').getBoundingClientRect().left;
  const target=visible.at(-1).t-range+range*(x-42)/(w-54);
  const s=visible.reduce((a,b)=>Math.abs(a.t-target)<Math.abs(b.t-target)?a:b);
  const tip=el('tip');
  tip.textContent=clock(s.t)+' / '+s.value+(team?' ('+s.low+'–'+s.high+')':'');
  tip.hidden=false;
  tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x))+'px';
};
el('plot').onpointerleave=()=>el('tip').hidden=true;
function route() {
  const selected=Number(new URLSearchParams(location.search).get('range'));
  range=[60,300,900].includes(selected)?selected:300;
  for(const b of document.querySelectorAll('[data-range]')) {
    b.setAttribute('aria-pressed',Number(b.dataset.range)===range);
    b.onclick=()=>{
      history.replaceState(null,'','?range='+b.dataset.range+location.hash);
      route();
    };
  }
  if(model){incidents();paint();}
}
window.addEventListener('hashchange',()=>{route();window.scrollTo(0,0);});
new ResizeObserver(paint).observe(el('plot'));
route();
