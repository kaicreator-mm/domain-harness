import assert from 'node:assert/strict';
import fs from 'node:fs';
import {digest} from '../r52-dm2-compact/compact.mjs';
export const resources=['caseExposures','tokenizations','transportCalls','promptTokens','completionTokens','nativeCalls'];
const exact=(a,b)=>Object.keys(a).sort().join('|')===b.slice().sort().join('|');
const integer=x=>Number.isSafeInteger(x)&&x>=0;
const zero=()=>Object.fromEntries(resources.map(k=>[k,0]));
// Technical-only ledger. Reservations are charged in full before operations; no retry/refund on failure.
// A crashed writer leaves a lock, requiring explicit recovery; truncated or changed records fail closed.
export function openTechnicalLedger(file,caps,purpose){
 assert.equal(purpose,'LOCAL_SYNTHETIC_TRANSPORT_TEST');assert(exact(caps,resources)&&resources.every(k=>integer(caps[k])),'CAPS');
 const lock=file+'.lock';const fd=fs.openSync(lock,'wx',0o600);let closed=false;
 const close=()=>{if(!closed){closed=true;fs.closeSync(fd);fs.unlinkSync(lock)}};
 try{
  if(!fs.existsSync(file)){const h={kind:'HEADER',purpose,caps};const f=fs.openSync(file,'wx',0o600);try{fs.writeFileSync(f,JSON.stringify({...h,hash:digest(h)})+'\n');fs.fsyncSync(f)}finally{fs.closeSync(f)}}
  const raw=fs.readFileSync(file,'utf8');assert(raw.endsWith('\n'),'TORN_LEDGER');const [header,...events]=raw.trimEnd().split('\n').map(x=>JSON.parse(x));const {hash,...h}=header;
  assert.deepEqual(h,{kind:'HEADER',purpose,caps});assert.equal(hash,digest(h),'HEADER_HASH');
  let previous=hash,spent=zero(),seq=0;const ids=new Set();
  function apply(event){const {hash,...e}=event;assert(exact(e,['seq','previous','id','charge'])&&e.seq===seq+1&&e.previous===previous&&hash===digest(e),'CHAIN');
   assert(typeof e.id==='string'&&e.id.length>0&&!ids.has(e.id),'REPLAY_ID');assert(exact(e.charge,resources)&&resources.every(k=>integer(e.charge[k]))&&resources.some(k=>e.charge[k]>0),'CHARGE');
   const next=Object.fromEntries(resources.map(k=>[k,spent[k]+e.charge[k]]));assert(resources.every(k=>integer(next[k])&&next[k]<=caps[k]),'CUMULATIVE_CAP');
   return {next,hash,id:e.id,seq:e.seq};
  }
  function commit(v){spent=v.next;previous=v.hash;seq=v.seq;ids.add(v.id)}
  for(const e of events)commit(apply(e));
  function reserve(id,partial){
   assert(!closed,'LEDGER_CLOSED');assert(Object.keys(partial).every(k=>resources.includes(k)),'RESOURCE');
   const e={seq:seq+1,previous,id,charge:{...zero(),...partial}},event={...e,hash:digest(e)},v=apply(event);
   const f=fs.openSync(file,'a',0o600);try{fs.writeFileSync(f,JSON.stringify(event)+'\n');fs.fsyncSync(f)}finally{fs.closeSync(f)}
   commit(v);return snapshot();
  }
  const snapshot=()=>({status:'TECHNICAL_ONLY_NO_DISPATCH',caps:{...caps},spent:{...spent},events:seq,chainHead:previous,dispatch:false});
  return {reserve,snapshot,close};
 }catch(e){close();throw e}
}
