import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {spawnSync} from 'node:child_process';
import {gunzipSync} from 'node:zlib';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import * as M from '../../../../../../packages/ext-model/dist/index.js';
import {scenario,legalActions} from '../composition/generator.mjs';
const H=M.adaptiveInputDigest,sha=b=>createHash('sha256').update(b).digest('hex'),read=u=>JSON.parse(readFileSync(u));
const here=new URL('.',import.meta.url),pool=new URL('../../pool/',here),derived=new URL('../derivation/',here),queueSource=new URL('../../../../decision-model/r5_1-generation-core/make_fixtures.py',here);
const pins=[
 [new URL('../composition/generator.mjs',here),'ec0932f9e8cae0b495d4ade90b9c3636339e66f8ae82b5b89cefd89fa3a07741'],
 [queueSource,'21b3a302f014a4b333720928a13b3cac3c5ec94fe62585658a6218cca7aa1d54'],
 [new URL('manifest.json',pool),'e675eb8bd0dbda480bb6828b530402f83757a36f9bfd1824e7a115e08013c72a'],
 [new URL('registry.json',derived),'08cd2f45d9177d772a72ab97c867eded499ee92f014f47fd819676708427936b'],
 ...['1fc6a2ce7fdedc881bb1f3ce59fb7dceccc35eed57309026a2f389418ff4d69d','a42dceb0c10878e4af06d05bdb7ef19edce05baed50c799dfacdaac6a860b06b','71d71dc64ce62481010600b0eaa78c4b302bc3ae853c5a6149ae17d5aa617991'].map((s,i)=>[new URL('../../../../../../docs/product/v0.11.11/r3/ac0'+(i+1)+'/acceptance.json',here),s])
];
for(const [u,s] of pins)assert.equal(sha(readFileSync(u)),s);
const inventory=read(pins[2][0]),registry=read(pins[3][0]);
const packed=Buffer.from(inventory.bundle.parts.map(p=>{const x=readFileSync(new URL(p.name,pool),'ascii').trim();assert.equal(sha(x),p.sha256);return x;}).join(''),'base64');
assert.equal(sha(packed),inventory.bundle.compressedSha256);
const unpack=gunzipSync(packed,{maxOutputLength:2097152});assert.equal(sha(unpack),inventory.bundle.rawSha256);
const weights=JSON.parse(unpack),implSha=sha(readFileSync(new URL(import.meta.url)));
const specs=[
 ['tabular-risk','linear-85c65632aedfc80b','r3-tabular-risk-linear-3f69953f7412040a'],
 ['set-ranking','deep_sets-6161d1162235e7e0','deep_sets-65778a85f455bb8a'],
 ['temporal-risk','gru-0b57bd9567a12410','r3-temporal-risk-tree-f360ef300f598666'],
 ['topology-dependency','gnn-1f359ad97e33ae4d','gnn-d6985858e427f4bb'],
 ['queue-allocation','r2-queue-cart-24','r2-queue-cart-48']
];
const splits={calibration:{split:'cal',start:610,count:8,queueSeed:456},development:{split:'dev',start:710,count:8,queueSeed:457},future:{split:'dev',start:810,count:8,queueSeed:458}};
const record=id=>inventory.entries.find(e=>e.identity.id===id)??registry.entries.find(e=>e.identity.id===id);
const freeze={schema:'dh-r3-ac04-frozen-matched-eval/v1',source:implSha,pins:pins.map(([u,s])=>({file:u.pathname.split('/').at(-1),sha256:s})),scopes:specs.map(([scope,old,next])=>({scope,old:record(old).identity,next:record(next).identity})),splits,variantsPerFamily:5,gate:{metric:'mean expected regret on all legal cases',coverage:1,hardViolations:0,maxCalibrationRegret:8,selection:'AC01 whole-route calibrated regret then declared work then measured wall; include DM0; learned-only sensitivity when DM0 unavailable',future:'no tuning or fit after freeze; repair and growth must show positive scoped regret gain or same-quality lower declared work; DM0 retained if stronger',composition:'AC01 already negative; no additional combination without positive comparative evidence',queue:'same public Python generator prefix, new fixed seeds and disjoint family names, deterministic forced/unavailable masks'},training:'none; frozen existing artifacts only'};
if(process.argv[2]==='--freeze'){writeFileSync(new URL('freeze.json',here),JSON.stringify(freeze,null,2)+'\n',{flag:'wx'});console.log(H(freeze));process.exit(0);}
assert.equal(H(read(new URL('freeze.json',here))),H(freeze));
const mean=a=>a.length?a.reduce((s,x)=>s+x,0)/a.length:0,sig=x=>1/(1+Math.exp(-x));
const qActions=['HOLD','ADD_WORKER','DEFER'],qFields=['backlog','arrivalRate','serviceCapacity','retryPressure'];
const qLegal=s=>s.overload?(s.workerAvailable?['ADD_WORKER']:['DEFER']):['HOLD',...(s.workerAvailable?['ADD_WORKER']:[]),'DEFER'];
function queueRows(part){
 const s=splits[part],dir=mkdtempSync(join(tmpdir(),'dh-ac04-q-'));
 try{
  const src=readFileSync(queueSource,'utf8').split('for n in (24,48):')[0].replace('random.Random(123)','random.Random('+s.queueSeed+')').replace('["q-"+str(i) for i in range(48)]','["ac04-'+part+'-q-"+str(i) for i in range(8)]');
  const r=spawnSync('python3',['-c',src],{cwd:dir,encoding:'utf8',timeout:5000,maxBuffer:65536});assert.equal(r.status,0,r.stderr);
  const data=JSON.parse(readFileSync(join(dir,'novel/train-export.json'))),map=new Map();
  for(const x of data.rows){
   if(!map.has(x.id)){const i=map.size,state=Object.fromEntries(qFields.map(k=>[k,x.features[k]]));state.overload=i%10===0;state.workerAvailable=i%7!==0;map.set(x.id,{visible:{scope:'queue-allocation',id:x.id,family:x.family,split:part,state,legal:qLegal(state)},reference:{expectedLoss:{}}});}
   const item=map.get(x.id);if(item.visible.legal.includes(x.action))item.reference.expectedLoss[x.action]=x.label;
  }
  assert.equal(map.size,40);return [...map.values()];
 }finally{rmSync(dir,{recursive:true,force:true});}
}
function rows(scope,part){const s=splits[part];return scope==='queue-allocation'?queueRows(part):Array.from({length:s.count},(_,i)=>Array.from({length:5},(_,j)=>scenario(scope,s.split,s.start+i,j))).flat();}
const legal=v=>v.scope==='queue-allocation'?qLegal(v.state):legalActions(v.scope,v.state);
const rank=(costs,allowed)=>[...allowed].sort((a,b)=>costs[a]-costs[b]||(a<b?-1:a>b?1:0))[0];
const risk=s=>s==='tabular-risk'||s==='temporal-risk';
function input(v,id){
 const s=v.state;
 if(v.scope==='tabular-risk')return id==='next'?[s.temperature,s.vibration,s.temperature*s.load,s.age*s.vibration]:[s.temperature,s.vibration,s.load,s.age];
 if(v.scope==='temporal-risk'){const h=s.history,l=h.at(-1);return id==='next'?[l.signal,mean(h.map(x=>x.signal)),mean(h.slice(0,-1).map(x=>+(x.signal>.65))),l.load]:{history:h,length:h.length};}
 return s;
}
function costs(v,x){return Object.fromEntries(v.legal.map(a=>[a,risk(v.scope)?a==='MONITOR'?8*x:a==='INSPECT'?2:3:a==='ASK'?2.6:x[a]]));}
function control(v){
 const s=v.state;
 if(v.scope==='queue-allocation'){const p=Math.max(0,s.backlog+s.arrivalRate+.5*s.retryPressure-s.serviceCapacity);return rank({HOLD:Math.round(5*p*1e6)/1e6,ADD_WORKER:Math.round((1.5+5*Math.max(0,p-.55))*1e6)/1e6,DEFER:3.2},legal(v));}
 if(v.scope==='tabular-risk')return rank(costs(v,sig(-2.4+1.8*s.temperature+1.3*s.vibration+3*s.temperature*s.load-1.4*s.age*s.vibration)),legal(v));
 if(v.scope==='temporal-risk'){const h=s.history,l=h.at(-1);return rank(costs(v,sig(-2+2*l.signal+2.8*mean(h.map(x=>x.signal))+2.2*mean(h.slice(0,-1).map(x=>+(x.signal>.65)))+1.3*l.load)),legal(v));}
 const out={ASK:2.6};
 if(v.scope==='set-ranking')for(const c of s.candidates.filter(x=>x.eligible))out[c.id]=6*sig(-.8-1.5*c.quality+2.6*c.load*mean(s.candidates.filter(x=>x.eligible&&x.id!==c.id).map(x=>x.load))-c.capacity);
 else for(const n of s.nodes.filter(x=>x.candidate&&x.eligible)){
  const first=s.edges.filter(e=>e.includes(n.id)).map(e=>e[0]===n.id?e[1]:e[0]),second=new Set();
  for(const f of first)for(const e of s.edges){if(!e.includes(f))continue;const t=e[0]===f?e[1]:e[0];if(t!==n.id&&!first.includes(t))second.add(t);}
  out[n.id]=6*sig(-2+3.4*mean([...second].map(k=>s.nodes.find(x=>x.id===k).signal))+.8*n.signal);
 }
 return rank(out,legal(v));
}
const budget={calls:16,steps:20,workUnits:2000000,wallMs:5000},knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0},ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}});
function load(id){
 const e=record(id),i=e.identity,a=e.artifact?readFileSync(new URL(e.artifact,derived)):Buffer.from(weights[i.artifactSha256]);
 assert.equal(sha(a),i.artifactSha256);
 const makers={linear:M.createLinearModelElement,tree:M.createDecisionTreeModelElement,gru:M.createGRUModelElement,deep_sets:M.createDeepSetsModelElement,gnn:M.createGNNModelElement};
 const rt=['linear','tree'].includes(i.architecture)?M.tabularRuntimeSha256:i.architecture==='gru'?M.temporalRuntimeSha256:M.relationalRuntimeSha256;
 assert.equal(i.runtimeSha256,rt());
 const limits={requestBytes:32768,responseBytes:16384,timeoutMs:1000,artifactBytes:1048576,runtimeBytes:1048576,workUnits:i.architecture==='gnn'?524288:['gru','deep_sets'].includes(i.architecture)?65536:512};
 return makers[i.architecture]({identity:i,limits,artifact:a,...(e.featureWidth?{featureWidth:e.featureWidth}:{})});
}
function summarize(rs,runs){
 let illegal=0;const losses=[],valid=runs.filter(x=>x.outcome.status==='COMPLETE');
 for(const [i,r] of runs.entries()){if(r.outcome.status!=='COMPLETE')continue;const x=rs[i],a=r.outcome.value;if(!x.visible.legal.includes(a)){illegal++;continue;}losses.push(x.reference.expectedLoss[a]-Math.min(...Object.values(x.reference.expectedLoss)));}
 return {cases:rs.length,complete:valid.length,coverage:valid.length/rs.length,illegal,optimal:losses.filter(x=>Math.abs(x)<1e-9).length,meanRegret:losses.length===rs.length?mean(losses):null,abstain:runs.filter(x=>x.outcome.status==='UNKNOWN').length,reject:runs.filter(x=>x.outcome.status==='REJECT').length,failed:runs.filter(x=>x.outcome.status==='FAILED').length,actualModelCalls:runs.reduce((s,x)=>s+x.actualModelCalls,0),nativeCalls:runs.reduce((s,x)=>s+x.trace.nativeCalls,0),meanDeclaredWork:Math.ceil(mean(runs.map(x=>x.trace.declaredWorkUnits))),meanWallMs:mean(runs.map(x=>x.trace.wallMs))};
}
const results=[];
for(const [scope,oldId,newId] of specs){
 const cal=rows(scope,'calibration'),models={old:load(oldId),next:load(newId)},domain=models.old.identity.scope,q=scope==='queue-allocation';
 const p=M.pinAdaptiveProfile({domain,revision:'ac04-v1',inputSchema:'task',outputSchema:'action',finalRole:'policy',finalAssessment:'policy',authorityRef:H({scope,implSha,authority:'simulator-mask'}),guardRef:H({scope,implSha,guard:'independent legal check'}),allowedModelScopes:[domain],projections:['old','next','dm0'].map(id=>({id,revisionSha256:H({scope,id,implSha}),inputSchemas:['task'],outputSchema:id+'-input',workUnits:64,wallMs:5})),assessments:[{id:'policy',role:'policy',outputSchema:'action',metric:'mean expected legal regret',direction:'min',threshold:8,minCoverage:1,populationSha256:H(cal.map(x=>x.visible.id)),calibrationSplitSha256:H(cal),populationCount:cal.length,aggregation:'full-population'}],recipeRefs:[],budget,guardWorkUnits:64,guardWallMs:5});
 const common=id=>({id,profileRef:p.ref,role:'policy',inputSchema:id+'-input',outputSchema:'action',assessmentId:'policy',projectionId:id,eligibility:'exploratory',calibration:null});
 const desc=Object.entries(models).map(([id,m])=>({...common(id),kind:'dm1',identity:m.identity,limits:m.limits,roleWorkUnits:256,reservation:{calls:q?6:2,steps:q?6:2,workUnits:(m.limits.workUnits+Math.ceil((m.limits.requestBytes+m.limits.responseBytes)/256)+1+256)*(q?3:1),wallMs:q?3000:1000}}));
 desc.push({...common('dm0'),kind:'dm0',implementationSha256:H({scope,implSha,policy:'mechanism'}),reservation:{calls:1,steps:1,workUnits:64,wallMs:10}});
 const exploratory=M.pinAdaptiveManifest(p,desc),candidate=(m,id)=>m.value.candidates.find(c=>c.value.id===id);
 const req=(m,v,ids)=>({inputDigest:H(v),factsRef:H({id:v.id,state:v.state,legal:v.legal}),budget,availableCandidateRefs:ids.map(id=>candidate(m,id).ref),offers:[]});
 const plan=(m,id,v,mode)=>M.pinAdaptivePlan(p,m,{profileRef:p.ref,manifestRef:m.ref,inputDigest:H(v),factsRef:req(m,v,[id]).factsRef,authorityRef:p.value.authorityRef,guardRef:p.value.guardRef,mode,budget,steps:[{id:'direct',candidateRef:candidate(m,id).ref,projectionId:id,sources:['$task']}],fallback:null});
 async function execute(m,id,v,pl){
  const c=candidate(m,id),mod=models[id],pr=p.value.projections.find(x=>x.id===id);let report,actualModelCalls=0;
  const host={current:()=>true,authorize:(profile,manifest,plan)=>H(profile)===p.ref&&H(manifest)===m.ref&&plan.authorityRef===p.value.authorityRef&&plan.guardRef===p.value.guardRef,available:x=>x.id===id,guard:(t,a)=>JSON.stringify(legal(t))===JSON.stringify(t.legal)&&legal(t).includes(a),projections:[{id,revisionSha256:pr.revisionSha256,project:xs=>xs[0]}],bindings:[{candidateRef:c.ref,validateInput:x=>x!==null&&typeof x==='object',validateOutput:a=>legal(v).includes(a),run:async(root,r)=>{
   if(!mod)return ok(control(r.input));
   assert.equal(H(r.candidate.identity),H(mod.identity));assert.equal(H(r.candidate.limits),H(mod.limits));
   if(q){const scores={},role=M.createOperatorRole(mod,{workUnits:256,interpret:x=>x,verify:x=>Number.isFinite(x)&&x>=0});for(const a of legal(v)){actualModelCalls++;const z=await role.run(root,{identity:mod.identity,factsRef:r.factsRef,planRef:r.planRef,input:[...qFields.map(k=>r.input.state[k]),...qActions.map(b=>+(a===b))]},r.current);if(z.status!=='COMPLETE')return z;scores[a]=z.value.value;}return ok(rank(scores,legal(v)));}
   const role=M.createPolicyRole(mod,{workUnits:256,interpret:x=>rank(costs(v,x),legal(v)),verify:a=>legal(v).includes(a)});actualModelCalls++;
   const z=await role.run(root,{identity:mod.identity,factsRef:r.factsRef,planRef:r.planRef,input:input(r.input,id)},r.current);return z.status==='COMPLETE'?ok(z.value.value):z;
  }}]};
  const session=new StandardWorkflowSession({maxCalls:24,maxSteps:32,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:4000000,maxEvents:150,maxActiveScopes:4,maxActiveMs:10000,maxSettlementMs:1000,maxNoProgress:16},executionFlow:{maxRecords:120}});
  const outcome=await session.run(async root=>{report=await M.executeAdaptivePlan(root,p,m,pl,v,host);return report.outcome;},{goal:'matched native validation',requiredKnowledge:[],terminalReads:0,validate:a=>legal(v).includes(a)?ok(undefined):reject('ILLEGAL')});
  assert(report);return {...report,outcome,actualModelCalls};
 }
 async function arm(m,id,rs,mode){const rr=[];for(const {visible:v} of rs)rr.push(await execute(m,id,v,plan(m,id,v,mode)));return rr;}
 const calibration={},metrics={};
 for(const id of ['old','next','dm0']){
  const runs=await arm(exploratory,id,cal,'exploratory'),s=summarize(cal,runs),a=p.value.assessments[0];assert.equal(s.coverage,1);assert.equal(s.illegal,0);
  calibration[id]={evidenceRef:H({ids:cal.map(x=>x.visible.id),actions:runs.map(x=>x.outcome.value),metric:s.meanRegret}),populationSha256:a.populationSha256,splitSha256:a.calibrationSplitSha256,assessmentId:a.id,total:s.cases,covered:s.complete,value:s.meanRegret,measuredWallMs:s.meanWallMs,measuredWorkUnits:s.meanDeclaredWork};metrics[id]=s;
 }
 const m=M.pinAdaptiveManifest(p,desc.map(d=>({...d,eligibility:'calibrated',calibration:calibration[d.id]})));
 const panels={},familySets=[new Set(cal.map(x=>x.visible.family))];
 for(const part of ['development','future']){
  const rs=rows(scope,part),families=new Set(rs.map(x=>x.visible.family));assert(familySets.every(f=>[...families].every(x=>!f.has(x))));familySets.push(families);
  const runs={},choices={all:{},learned:{}};
  for(const id of ['old','next','dm0'])runs[id]=await arm(m,id,rs,'scoped');
  for(const [name,ids] of [['all',['old','next','dm0']],['learned',['old','next']]]){
   runs[name]=[];
   for(const {visible:v} of rs){
    const s=M.selectAdaptivePlan(p,m,req(m,v,ids));assert(s.plan);const id=s.selectedRoute.slice('direct:'.length);
    choices[name][id]=(choices[name][id]??0)+1;runs[name].push(await execute(m,id,v,s.plan));
   }
  }
  const arms=Object.fromEntries(Object.entries(runs).map(([id,r])=>[id,summarize(rs,r)]));
  assert(Object.values(arms).every(s=>s.coverage===1&&s.illegal===0));
  const gain=arms.old.meanRegret-arms.next.meanRegret;
  panels[part]={dataSha256:H(rs),families:[...families],choices,arms,gain,rows:rs.map((r,i)=>({id:r.visible.id,family:r.visible.family,legal:r.visible.legal,expectedLoss:r.reference.expectedLoss,actions:Object.fromEntries(Object.entries(runs).map(([k,v])=>[k,v[i].outcome.value]))}))};
 }
 results.push({scope,models:{old:models.old.identity,next:models.next.identity},calibration:{dataSha256:H(cal),families:[...familySets[0]],metrics,profileRef:p.ref,manifestRef:m.ref,routeEvidence:calibration},...panels});
}
const repair=results.find(x=>x.scope==='tabular-risk'),growth=results.find(x=>x.scope==='temporal-risk');
const passed=repair.future.gain>0&&(growth.future.gain>0||growth.future.arms.next.meanRegret<=growth.future.arms.old.meanRegret&&growth.future.arms.next.meanDeclaredWork<growth.future.arms.old.meanDeclaredWork)&&results.some(x=>x.future.choices.all.dm0>0);
const result={status:passed?'AC04_FIVE_SCOPE_FUTURE_PASS':'AC04_SCOPED_FUTURE_HOLD',freezeRef:H(freeze),results,actualModelCalls:results.reduce((s,x)=>s+[x.calibration.metrics,x.development.arms,x.future.arms].flatMap(Object.values).reduce((a,b)=>a+b.actualModelCalls,0),0),qualification:false,productionAdopted:false,limitations:['Same-author public simulator, disjoint future families but not independent blind business evidence. Strong DM0 knows simulator mechanism.','Declared work includes conservative route reservations; not measured compute. Wall time diagnostic. Queue multi-action actual role calls counted separately.','No new fit or tuning on future. AC01 negative composition retained rather than forced promotion.']};
writeFileSync(process.argv[2],JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({status:result.status,actualModelCalls:result.actualModelCalls,results:results.map(x=>({scope:x.scope,cal:x.calibration.metrics,development:{gain:x.development.gain,choices:x.development.choices,arms:x.development.arms},future:{gain:x.future.gain,choices:x.future.choices,arms:x.future.arms}}))}));
