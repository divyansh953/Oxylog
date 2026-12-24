'use strict';
const rules = el('rules');
el('settings').hidden=false;
el('settings').className='primary';
el('settings').textContent='Device & alerts';
el('export').onclick=()=>location.assign('/export.csv');
el('context').textContent='Confirm sensor readiness before enabling alerts for each session.';
rules.innerHTML=`
  <fieldset><legend>Arduino Uno R3</legend>
    <label>USB port<select name="port"></select></label>
    <button id="flash" type="button">Upload sketch</button>
    <small id="boardHelp"></small>
  </fieldset>
  <fieldset><legend>Alert rules</legend>
    <label>Upper limit<input type="number" name="limit" min="1" max="1023" placeholder="ADC counts"></label>
    <label>Spike increase<input type="number" name="jump" min="1" max="1023" placeholder="Above recent median"></label>
    <label class="check"><input type="checkbox" name="ready"> Sensor ready, arm alerts for this session</label>
    <small>Set both values from your device. Check warm-up and calibration before arming.</small>
  </fieldset>
  <fieldset><legend>Email delivery</legend>
    <label class="check"><input type="checkbox" name="email"> Send pending and new alerts</label>
    <label>Gmail sender<input type="email" name="user" placeholder="sender@example.com"></label>
    <label>Gmail app password<input type="password" name="password" autocomplete="new-password"></label>
    <label>Send to<input type="email" name="recipient" placeholder="recipient@example.com"></label>
    <small>Use an app password, never your account password. Windows protects the saved credential on this PC.</small>
  </fieldset>
  <button class="primary">Save settings</button><button type="button" id="cancel">Cancel</button>
  <small id="feedback" role="status"></small>`;
const fields=rules.elements;
let portList='';
function ports() {
  const choices=[...new Set(['auto',...model.ports,model.settings.port])];
  if(portList!==choices.join(',')){
    const saved=fields.port.value;
    fields.port.replaceChildren(...choices.map(p=>new Option(p==='auto'?'Automatic':p,p)));
    fields.port.value=choices.includes(saved)?saved:model.settings.port;
    portList=choices.join(',');
  }
  el('flash').disabled=!model.canFlash || !model.connectedPort || fields.port.value!==model.settings.port || model.usb==='Uploading';
  el('boardHelp').textContent=model.firmware||(!model.canFlash?'Use the Arduino IDE to upload firmware/Oxylog/Oxylog.ino.':
    !model.connectedPort?'Plug in the Uno. For compatible boards, select a USB port and save.':
    'Selected '+model.connectedPort+'. Upload only if the Oxylog sketch is missing.');
}
el('settings').onclick=()=>{
  if(!model)return;
  rules.hidden=!rules.hidden;
  if(rules.hidden)return;
  ports();
  for(const input of rules.querySelectorAll('[name]')){
    const v=model.settings[input.name];
    if(input.type==='checkbox')input.checked=v;
    else input.value=v??'';
  }
  fields.password.placeholder=model.settings.saved?'Saved on this device':'App password';
  el('feedback').textContent='';
};
el('cancel').onclick=()=>{rules.reset();rules.hidden=true;};
fields.port.onchange=ports;
async function post(path,body) {
  const response=await fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  if(!response.ok)throw Error(await response.text());
}
el('flash').onclick=async()=>{
  const port=model.connectedPort;
  if(!port || !confirm('Replace the current Arduino sketch on '+port+' with Oxylog? This overwrites the board program.'))return;
  try {
    await post('/flash',{confirm:port});
    fields.ready.checked=false;
    el('feedback').textContent='Upload requested. Keep the USB cable connected.';
  } catch(err){el('feedback').textContent=err.message;}
};
rules.onsubmit=async e=>{
  e.preventDefault();
  const body=Object.fromEntries(new FormData(rules));
  for(const k of ['ready','email'])body[k]=fields[k].checked;
  for(const k of ['limit','jump'])body[k]=Number(body[k])||null;
  try {
    await post('/settings',body);
    fields.password.value='';
    rules.hidden=true;
    el('settings').textContent='Settings saved';
    setTimeout(()=>el('settings').textContent='Device & alerts',2000);
  } catch(err){el('feedback').textContent=err.message;}
};
async function poll() {
  try {
    const response=await fetch('/data',{signal:AbortSignal.timeout(3000)});
    if(!response.ok)throw Error();
    const data=await response.json();
    data.disconnected=data.usb!=='Connected';
    if(data.connectedPort && !data.disconnected)data.usb=data.connectedPort+' connected';
    render(data);
    if(!rules.hidden)ports();
    if(!data.samples.length) {
      const title=data.connectedPort?'Waiting for the first reading':'Connect your Uno R3 via USB';
      const next=data.connectedPort?'Close Arduino Serial Monitor to free the port.':
        'Use a data cable and connect the MQ-2 analog output to A0.';
      el('empty').innerHTML='<strong>'+title+'</strong><br>'+next+
        '<br>Open Device &amp; alerts for one-time sketch setup.';
    }
    const quiet=['Waiting for Uno','Waiting for data','Connecting'].includes(data.usb);
    notice(data.firmware|| (data.disconnected && (!quiet||data.samples.length)?'USB input unavailable. Check the port and close Serial Monitor.':''));
  } catch {
    if(model)render({...model,disconnected:true,usb:'Unknown',sync:'Unknown',email:'Unknown'});
    notice('Host unavailable. Restart Oxylog to reconnect.');
  }
  setTimeout(poll,1000);
}
poll();
