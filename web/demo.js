'use strict';
// Synthetic data only. The demo has no network, USB or delivery adapter.
const demo={samples:[],events:[],ready:true,limit:500,jump:115,
  usb:'Simulated',sync:'Demo only',email:'Disabled'};
let quiet=0, pulse=0, step=0;
function sample(t) {
  const i=step++;
  const scheduled=[130,383,692,827].find(n=>i>=n && i<n+24);
  const offset=scheduled===undefined ? 0 : i-scheduled;
  const extra=scheduled===undefined?0:(scheduled===692?235:445)*Math.exp(-offset/12);
  const value=Math.min(1023,Math.round(212+26*Math.sin(i/22)+12*Math.cos(i/7)+
    7*Math.sin(i/2)+11*Math.sin(i*11)+extra+pulse));
  pulse*=0.78;
  const history=demo.samples.slice(-5).map(s=>s.value).sort((a,b)=>a-b);
  let event=demo.events[0];
  const active=event && event.end===null;
  const base=active?event.base:history[2];
  const high=value>=demo.limit, spike=base!==undefined&&value-base>=demo.jump;
  if (high||spike) {
    quiet=0;
    if(!active) {
      event={start:t,end:null,base,peak:value,mail:'Demo only',
        reason:high && spike?'Limit + spike':high?'Limit':'Spike'};
      demo.events.unshift(event);
      demo.events.length=Math.min(200,demo.events.length);
    }
  } else if(active && ++quiet>=5) event.end=t;
  if(event && event.end===null) event.peak=Math.max(event.peak,value);
  demo.samples.push({t,value});
  if(demo.samples.length>900)demo.samples.shift();
}
el('context').textContent='Simulated readings only. Try a spike to see how an incident opens and clears. No email is sent.';
el('settings').hidden=el('simulate').hidden=false;
el('settings').onclick=()=>{
  const form=el('rules');
  form.hidden=!form.hidden;
  form.elements.limit.value=demo.limit;
  form.elements.jump.value=demo.jump;
  el('help').textContent='These example values affect this demo only. Refresh to reset.';
};
el('rules').onsubmit=e=>{
  e.preventDefault();
  demo.limit=Number(e.target.elements.limit.value);
  demo.jump=Number(e.target.elements.jump.value);
  e.target.hidden=true;
  render(demo);
};
el('simulate').onclick=()=>{
  pulse=534;
  sample(now());
  render(demo);
};
const origin=Math.floor(now());
for(let i=899;i>=0;i--)sample(origin-i);
render(demo);
setInterval(()=>{sample(now());render(demo);},1000);
