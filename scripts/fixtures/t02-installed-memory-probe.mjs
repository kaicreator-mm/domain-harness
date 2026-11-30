import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, realpathSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { ClientWorkflowStoreElement, DurableRebindManifest, StandardWorkflowSession, WorkflowMemoryElement } from '@kaicreator/domain-harness';

// 仓外安装消费者只依赖包根；使用独立声明数据构造受信连续性身份。
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):Array.isArray(v)?'['+v.map(canonical).join(',')+']':'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}';
const ok=value=>({kind:'accepted',value}),deny=code=>({kind:'rejected',code});
const take=r=>{assert.equal(r.kind,'accepted',r.code);return r.value;};
const quantity={id:'qty',version:1,encode:v=>v.toString(),decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?ok(BigInt(v)):deny('CODEC_INVALID')};
const date={id:'inspection-date',version:1,encode:v=>v.toISOString(),decode:v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?ok(new Date(v)):deny('CODEC_INVALID')};
const scope={kind:'task',id:'customer-order'},target={kind:'task',id:'reservation-task'};
let dateCurrent=true,allowCross=true,permit=true,targetMember=true,sourceMember=true,now=1000,known;
const field=(codec,confirm)=>({codec,scopes:['task','user'],maxEntries:8,retentionMs:1000,confirm});
const direct=(c,name)=>c.origin==='user'&&c.provenance[0]?.sourceId===name?ok({value:c.value,confirmation:{status:'confirmed',source:c.provenance[0]}}):deny('SCOPE_DENIED');
const catalog={id:'catalog',pin:'v1',fields:{
  quantity:field(quantity,c=>direct(c,'quantity')),
  reservation:field(quantity,c=>allowCross&&c.origin==='derived'&&c.sources.length===2&&c.sources[0]?.domainId==='catalog'&&c.sources[0]?.fieldKey==='quantity'&&c.sources[1]?.domainId==='repair'&&c.sources[1]?.fieldKey==='due'?
    ok({value:c.value,confirmation:{status:'derived',source:c.provenance[0]}}):deny('SCOPE_DENIED')),
}};
const repair={id:'repair',pin:'v1',fields:{due:field(date,c=>dateCurrent?direct(c,'due'):deny('SCOPE_DENIED'))}};
const manifest=DurableRebindManifest.declare(r=>{r.memory(catalog);r.memory(repair);});
const describe=d=>({kind:'memory',key:d.id,descriptor:{id:d.id,pin:d.pin,fields:Object.keys(d.fields).sort().map(key=>{
  const f=d.fields[key];return {key,codec:{id:f.codec.id,version:f.codec.version},scopes:f.scopes,maxEntries:f.maxEntries,retentionMs:f.retentionMs};
})}});
const manifestDigest=createHash('sha256').update('dh-rebind-manifest-v1\0').update(canonical([describe(catalog),describe(repair)])).digest('hex');
const policy={authorize:r=>permit&&(r.scope.kind!=='task'||r.scope.id===scope.id&&sourceMember||r.scope.id===target.id&&targetMember)?ok(undefined):deny('SCOPE_DENIED'),currentOwner:()=>({id:'installed-memory',hostId:'local',processId:process.pid,incarnationNonce:'fixture'}),
  trustedNow:()=>ok({wallMs:now,sourceId:'clock'}),confirmContinuity:i=>known&&canonical(i)===canonical(known)?ok(undefined):deny('RESTORE_UNPROVEN'),
  confirmExclusiveMaintenance:()=>ok(undefined),confirmFormerStopped:()=>deny('OWNER_UNPROVEN'),verifyCurrentness:async()=>deny('RESTORE_UNPROVEN')};
const dir=realpathSync(mkdtempSync(join(tmpdir(),'dh-installed-memory-'))),path=join(dir,'memory.sqlite');
const options={path,namespace:'app',storeId:'installed-memory',declarations:manifest,policy};
const candidate=(sourceId,value,revision='v1')=>({value,origin:'user',sources:[],provenance:[{sourceId,revision,scope}]});
let store;
try {
  store=take(ClientWorkflowStoreElement.open(options,'create-new'));
  const limits=take(store.inspectLimits());
  known={path,namespace:'app',storeId:options.storeId,generation:0,manifestDigest,policyRevision:limits.revision,policyDigest:limits.digest};
  const a=take(store.memory(catalog)),b=take(store.memory(repair));
  assert.ok(a instanceof WorkflowMemoryElement);
  assert.equal(store.memory({...catalog}).kind,'rejected');
  const qty=take(a.capture('quantity',scope,candidate('quantity',6n)));
  const due=new Date('2027-01-08T00:00:00.000Z'),dateRef=take(b.capture('due',scope,candidate('due',due)));
  const derived={value:42n,origin:'derived',sources:[qty,dateRef],provenance:[...candidate('quantity',6n).provenance,...candidate('due',due).provenance]};
  allowCross=false;assert.equal(a.capture('reservation',scope,derived).kind,'rejected');allowCross=true;
  assert.equal(a.capture('reservation',scope,{...derived,sources:[qty,{...dateRef,fieldKey:'quantity'}]}).kind,'rejected');
  const joined=take(a.capture('reservation',scope,derived));
  assert.deepEqual(take(a.handoff(joined,target)),joined);
  targetMember=false;assert.equal(a.handoff(joined,target).kind,'rejected');targetMember=true;
  assert.equal(a.handoff(joined,{kind:'task',id:'foreign'}).kind,'rejected');
  sourceMember=false;assert.equal(a.read('reservation',joined).kind,'rejected');
  assert.equal(a.queryMetadata('reservation',{scope,limit:1,maxExamined:1}).kind,'rejected');
  assert.equal(a.handoff(joined,target).kind,'rejected');sourceMember=true;
  const execute=()=>new StandardWorkflowSession({maxCalls:1,maxSteps:3,maxDepth:0}).run(()=>{
    const r=a.read('reservation',joined);
    return r.kind==='accepted'?{status:'COMPLETE',value:r.value.value}:{status:'REJECT',reason:{code:'MEMORY_DENIED',message:'source unavailable'}};
  });
  assert.deepEqual(await execute(),{status:'COMPLETE',value:42n});
  assert.deepEqual(take(b.read('due',dateRef)).value,due);
  assert.deepEqual(take(a.read('reservation',joined)).sources,[qty,dateRef]);
  assert.equal(a.read('quantity',joined).kind,'rejected');
  assert.equal(Object.hasOwn(take(a.metadata(joined)),'value'),false);
  dateCurrent=false;assert.equal((await execute()).status,'REJECT');dateCurrent=true;
  assert.equal(take(a.query('reservation',{scope,limit:1,maxExamined:1})).records[0].value,42n);
  permit=false;assert.equal(a.read('reservation',joined).kind,'rejected');permit=true;
  take(store.close());
  store=take(ClientWorkflowStoreElement.open(options,'open-known'));
  const aa=take(store.memory(catalog)),bb=take(store.memory(repair));
  assert.equal(take(aa.read('reservation',joined)).value,42n);
  const revised=take(aa.correct('quantity',qty,candidate('quantity',7n,'v2')));
  assert.equal(aa.read('reservation',joined).kind,'rejected');
  assert.equal(take(aa.metadata({...joined,revision:joined.revision+1})).status,'invalidated');
  assert.equal(take(aa.read('quantity',revised)).value,7n);
  assert.deepEqual(take(bb.read('due',dateRef)).value,due);
  take(bb.revoke(dateRef));
  assert.equal(bb.read('due',dateRef).kind,'rejected');
  assert.equal(bb.capture('due',scope,candidate('due',due)).kind,'rejected');
  now=2000;assert.equal(aa.read('quantity',revised).kind,'rejected');
} finally {store?.close();rmSync(dir,{recursive:true,force:true});}
console.log('T02_MEMORY_ROOT_PASS');
