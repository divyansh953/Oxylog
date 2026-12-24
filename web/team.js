'use strict';
const login=el('signin');
el('panel').hidden=true;
login.hidden=false;
login.innerHTML='<h1>Team access</h1><form><label>Read-only access key<input required type="password" autocomplete="off"></label><button class="primary">Open dashboard</button><small role="status">Use your private Oxylog viewer key.</small></form>';
el('context').textContent='Ten-second summaries. The chart shows the range and last value in each interval. A late upload can include earlier readings.';
el('units').textContent='CSV includes the latest 90 summaries';
const signout=document.createElement('button');
signout.textContent='Sign out';
signout.onclick=()=>location.reload();
document.querySelector('.actions').append(signout);
let token, busy=false, timer;
async function refresh() {
  if(!token || busy || document.hidden)return;
  busy=true;
  try {
    const response=await fetch('?action=read',{headers:{Authorization:'Bearer '+token},signal:AbortSignal.timeout(20000)});
    if(response.status===401){
      if(login.hidden)return location.reload();
      login.querySelector('small').textContent='Access denied. Check your key.';
      token='';
      return;
    }
    if(!response.ok)throw Error();
    const data=await response.json();
    login.hidden=true;
    el('panel').hidden=false;
    const stale=!data.samples.length||now()-data.samples.at(-1).t>35;
    render({...data,usb:stale?'Unknown':'Recent data',sync:stale?'Awaiting upload':'Current',email:'See incidents'});
    notice(stale?'Waiting for a recent upload. Local monitoring may still be running.':'');
  } catch {
    if(login.hidden) {
      if(model) render({...model,disconnected:true,usb:'Unknown',sync:'Unavailable'});
      notice('Could not update. Showing the last available data.');
    } else login.querySelector('small').textContent='Connection failed. Try again.';
  } finally {
    busy=false;
    login.querySelector('button').disabled=false;
    clearTimeout(timer);
    if(token && login.hidden)timer=setTimeout(refresh,15000);
  }
}
document.addEventListener('visibilitychange',refresh);
login.querySelector('form').onsubmit=e=>{
  e.preventDefault();
  token=login.querySelector('input').value.trim();
  login.querySelector('input').value='';
  login.querySelector('button').disabled=true;
  login.querySelector('small').textContent='Connecting to Neon…';
  refresh();
};
