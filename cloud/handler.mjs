import { neon } from '@neondatabase/serverless';
import { timingSafeEqual } from 'node:crypto';

const headers = {'Cache-Control':'no-store', 'X-Content-Type-Options':'nosniff',
  'Referrer-Policy':'no-referrer','X-Frame-Options':'DENY'};
const reply = (data,status=200) => Response.json(data, {status,headers});
const adc = n => Number.isInteger(n) && n>=0 && n<=1023;
const matches = (a,b) => !!b && Buffer.byteLength(a)===Buffer.byteLength(b) &&
  timingSafeEqual(Buffer.from(a),Buffer.from(b));

function records(data) {
  const {device, samples,events,limit,jump,ready} = data;
  if(!/^[a-f0-9]{32}$/.test(device) || !Array.isArray(samples) || samples.length>500 ||
     !Array.isArray(events) || events.length>200 || (limit!=null&&!adc(limit)) ||
     (jump!=null&&!adc(jump))) throw Error();
  const rows=[];
  function add(kind,key,observed,body) {
    if(!Number.isFinite(observed) || observed<=0 || observed>Date.now()/1000+600) throw Error();
    rows.push({source:device,kind,key:String(key),observed,data:body});
  }
  for(const {t,bucket,low,high,n,value,gap} of samples) {
    if(![low,high,value].every(adc) || low>value || value>high ||
       !Number.isInteger(n) || n<1 || Math.floor(t/10)!==bucket) throw Error();
    add('sample',bucket,t,{t,low,high,n,value,gap:gap?1:0});
  }
  for(const {id,start,end,peak,reason,mail} of events) {
    if(!Number.isInteger(id) || !adc(peak) || (end!==null&&!Number.isFinite(end)) ||
       !['Limit','Spike','Limit + spike'].includes(reason) ||
       !['Pending','Accepted','Unconfirmed'].includes(mail)) throw Error();
    add('incident',id,start,{start,end,peak,reason,mail});
  }
  add('settings','current',Date.now()/1000,{limit,jump,ready:!!ready});
  return rows;
}

export async function fetchRequest(request, page='') {
  const action=new URL(request.url).searchParams.get('action');
  if(!action) return new Response(page, { headers:{...headers,
    'Content-Type':'text/html; charset=utf-8',
    'Content-Security-Policy':"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"} });
  const auth=request.headers.get('authorization')||'';
  const token=auth.startsWith('Bearer ')?auth.slice(7):'';
  const write=action==='upload' && request.method==='POST';
  const read=action==='read' && request.method==='GET';
  const allowed=write ? matches(token,process.env.UPLOAD_KEY) :
    read && (process.env.VIEW_KEYS||'').split(',').some(k=>matches(token,k));
  if(!allowed) return reply({error:'Unauthorized'},401);
  try {
    const sql=neon(process.env.DATABASE_URL);
    if(write) {
      let rows;
      try { rows=records(await request.json()); }
      catch { return reply({error:'Invalid batch'},400); }
      await sql.transaction([
        sql`INSERT INTO oxylog.records (source,kind,key,observed,data)
            SELECT source,kind,key,observed,data FROM jsonb_to_recordset(${JSON.stringify(rows)}::jsonb)
            AS x(source text,kind text,key text,observed double precision,data jsonb)
            ON CONFLICT(source,kind,key) DO UPDATE SET data=excluded.data,observed=excluded.observed`,
        sql`DELETE FROM oxylog.records WHERE observed < extract(epoch from now() - interval '30 days')
            AND (kind != 'incident' OR data->>'end' IS NOT NULL)`
      ]);
      return reply({saved:true});
    }
    const [samples,events,settings]=await sql.transaction([
      sql`SELECT data FROM oxylog.records WHERE kind='sample' ORDER BY observed DESC LIMIT 90`,
      sql`SELECT data FROM oxylog.records WHERE kind='incident' ORDER BY observed DESC LIMIT 200`,
      sql`SELECT data FROM oxylog.records WHERE kind='settings' ORDER BY observed DESC LIMIT 1`
    ]);
    return reply({...settings[0]?.data, samples:samples.reverse().map(s=>s.data),events:events.map(e=>e.data)});
  } catch { return reply({error:'Database unavailable'},503); }
}
