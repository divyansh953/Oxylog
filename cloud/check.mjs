import assert from 'node:assert/strict';
import {fetchRequest} from './handler.mjs';
const get = (key,method='GET') => fetchRequest(new Request('https://example.org/?action='+
  (method==='GET'?'read':'upload'), {method,headers:{authorization:'Bearer '+key}}));
process.env.VIEW_KEYS='owner,viewer';
process.env.UPLOAD_KEY='writer';
for (const k of ['','writer','wrong']) assert.equal((await get(k)).status,401);
for (const k of ['','viewer','owner']) assert.equal((await get(k,'POST')).status,401);
console.log('Private route authorization checks passed');
