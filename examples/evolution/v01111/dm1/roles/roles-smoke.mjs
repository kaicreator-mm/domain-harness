import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,sep} from 'node:path';
import {pathToFileURL} from 'node:url';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
const [modelRoot,modulePath,output]=process.argv.slice(2),rootDir=resolve(modelRoot)+sep,m=await import(pathToFileURL(resolve(modulePath)).href);
const sha=b=>createHash('sha256').update(b).digest('hex'),bytes=p=>readFileSync(rootDir+p),json=p=>JSON.parse(bytes(p));
const inventory=json('registered-reload-result.json').rows,extra=json('supplemental-result.json').rows;
const limits={requestBytes:16384,responseBytes:16384,timeoutMs:1500,artifactBytes:1048576,runtimeBytes:1048576,workUnits:524288};
const ok=value=>({status:'COMPLETE',value}),stop=(status,code)=>({status,reason:{code,message:code}});
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const finite=Number.isFinite,prob=x=>finite(x)&&x>=0&&x<=1;
const cfg=(a,arch,schema,scope,recipe,runtimeSha256,featureWidth)=>({artifact:a,identity:{id:arch+'-'+sha(a).slice(0,16),revision:'1',architecture:arch,schema,scope,recipe,artifactSha256:sha(a),runtimeSha256},limits,...(featureWidth?{featureWidth}:{})});
function fromRow(r,factory,runtime,width){const a=bytes(r.artifact.path);assert.equal(sha(a),r.artifact.sha256);return factory(cfg(a,r.route,r.schema,r.scopeId,r.recipeRow,runtime(),width));}
const req=(model,input,revision=0)=>({identity:model.identity,factsRef:'technical-state-'+revision,planRef:'role-guard-v1',input});
async function sessionRun(fn,guard=()=>ok(undefined),maxCalls=32){
 const session=new StandardWorkflowSession({maxCalls,maxSteps:64,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:8000000,maxEvents:500,maxActiveScopes:8,maxActiveMs:8000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:300}});
 const result=await session.run(root=>root.child(0,fn),{goal:'typed DM1 role research witness',requiredKnowledge:[],terminalReads:0,validate:guard});
 const flow=session.executionFlow();return {result,records:flow.records.filter(r=>r.kind==='decision').map(r=>r.metadata),nodeRecords:flow.records.filter(r=>r.kind==='node').length};
}
const simple=(role,model,input)=>sessionRun(child=>role.run(child,req(model,input),()=>true));
const contract=(interpret,verify)=>({workUnits:256,interpret,verify});
const opRow=inventory.find(r=>r.route==='linear'&&r.objective==='binary-outcome'),op=fromRow(opRow,m.createLinearModelElement,m.tabularRuntimeSha256,4);
const A=m.createOperatorRole(op,contract(x=>({risk:x}),v=>prob(v.risk)));
const a=await simple(A,op,[.3,.4,.5,.6]);assert.equal(a.result.status,'COMPLETE');assert.equal(a.result.value.authority,'advisory-result');
const riskRow=inventory.find(r=>r.route==='gru'),risk=fromRow(riskRow,m.createGRUModelElement,m.temporalRuntimeSha256);
const C=m.createStateEstimationRole(risk,contract(x=>({estimatedRisk:x,uncertainty:'uncalibrated'}),v=>prob(v.estimatedRisk)&&v.uncertainty==='uncalibrated'));
const c=await simple(C,risk,riskRow.technicalInput);assert.equal(c.result.status,'COMPLETE');assert.equal(c.result.value.authority,'estimate-not-fact');
const er=inventory.find(r=>r.route==='deep_sets'&&r.objective==='pointwise-expected-cost'),em=fromRow(er,m.createDeepSetsModelElement,m.relationalRuntimeSha256);
const candidates=er.technicalInput.candidates.filter(v=>v.eligible).map(v=>v.id);
const E=m.createEvaluationRole(em,contract(scores=>({criterion:'expected-cost',scores,rank:Object.keys(scores).sort((a,b)=>scores[a]-scores[b]||a.localeCompare(b))}),v=>v.rank.length===candidates.length&&v.rank.every(id=>candidates.includes(id)&&finite(v.scores[id]))));
const e=await simple(E,em,er.technicalInput);assert.equal(e.result.status,'COMPLETE');assert.equal(e.result.value.authority,'assessment-not-hard-guard');
const eReject=await sessionRun(child=>E.run(child,req(em,er.technicalInput),()=>true),()=>stop('REJECT','HOST_HARD_GUARD'));assert.equal(eReject.result.status,'REJECT');
const drow=extra.find(r=>r.group==='BR05'&&r.route==='demand-linear-native-optimizer');
assert.equal(sha(bytes(drow.source.path)),drow.source.sha256);const dAsset=json(drow.source.path).scopes.find(s=>s.kind===drow.selector.kind).assets.find(s=>s.route===drow.selector.route).asset;
const db=Buffer.from(JSON.stringify(dAsset));assert.equal(sha(db),drow.extractedAssetSha256);
const dm=m.createLinearModelElement(cfg(db,'linear',dAsset.schema,drow.scopeId,drow.route,m.tabularRuntimeSha256(),9));
const st=Object.freeze({...drow.technicalInput}),x=[st.stock/12,st.unit/5,st.budget/30,st.recent/12,st.trend/2,...[0,1,2,3].map(z=>Number(z===st.category))];
async function simulate(q){
 const D=m.createSimulationRole(dm,contract(raw=>{const demand=Math.max(0,20*raw),available=st.stock+q;return {scenario:'one-period',order:q,estimatedDemand:demand,nextStock:Math.max(0,available-demand),unmetDemand:Math.max(0,demand-available)};},
 v=>Number.isInteger(v.order)&&v.order>=0&&v.order*st.unit<=st.budget&&[v.estimatedDemand,v.nextStock,v.unmetDemand].every(y=>finite(y)&&y>=0)&&Math.abs(v.nextStock-v.unmetDemand-(st.stock+v.order-v.estimatedDemand))<1e-9));
 return simple(D,dm,x);
}
const d0=await simulate(0),d8=await simulate(8);for(const d of [d0,d8]){assert.equal(d.result.status,'COMPLETE');assert.equal(d.result.value.authority,'hypothesis-not-observation');}assert.equal(d0.result.value.value.estimatedDemand,d8.result.value.value.estimatedDemand);assert.notDeepEqual(d0.result.value.value,d8.result.value.value);
const denied=await simulate(100);assert.equal(denied.result.status,'REJECT');
const bbytes=bytes('remaining-reload/direct-policy.json');assert.equal(sha(bbytes),'3995cb9381caa35619c4d8c8ccecceb46e1f562076a80df9af590bb53b67598d');
const bm=m.createCartPolicyModelElement(cfg(bbytes,'tree','dm1-b-exposed-duration-cap-tree/v1','workshop-bounded-policy','R1-CART',m.tabularRuntimeSha256(),3));
async function policy(initial,world){
 const state=structuredClone(initial);let revision=0,reads=0;const trace=[];
 const verify=v=>v?.classification==='exceeds'&&state.base+(state.a??0)+(state.b??0)>state.cap||v?.classification==='within'&&state.a!==null&&state.b!==null&&state.base+state.a+state.b<=state.cap?ok(undefined):stop('REJECT','CAP_RESULT_INVALID');
 const out=await sessionRun(async child=>{
  for(let i=0;i<3;i++){
   const rev=revision,features=[state.base+(state.a??0)+(state.b??0)-state.cap,Number(state.a!==null),Number(state.b!==null)],offered=['direct-within','direct-exceeds',...(state.a===null?['read-a']:[]),...(state.b===null?['read-b']:[])];
   const B=m.createPolicyRole(bm,contract(action=>action,action=>offered.includes(action)));
   const decision=await B.run(child,req(bm,{features,offered},revision),()=>revision===rev);if(decision.status!=='COMPLETE')return decision;
   assert.equal(decision.value.authority,'proposal-only');const action=decision.value.value;trace.push({revision,features,action});
   if(action.startsWith('direct-')){const value={classification:action.slice(7)};return verify(value).status==='COMPLETE'?ok(value):stop('REJECT','CAP_RESULT_INVALID');}
   const key=action==='read-a'?'a':action==='read-b'?'b':null;if(!key)return stop('REJECT','ILLEGAL_NODE');
   const node={id:action,goal:'actual isolated read',requiredKnowledge:[],before:input=>input.key===key&&state[key]===null&&revision===rev?ok(undefined):stop('REJECT','STALE_OR_ILLEGAL'),run:input=>{reads++;return ok({duration:world[input.key]});},after:(_input,actual)=>actual.kind==='returned'&&actual.outcome.status==='COMPLETE'&&Number.isSafeInteger(actual.outcome.value.duration)&&actual.outcome.value.duration>=1&&actual.outcome.value.duration<=12?ok(undefined):stop('REJECT','INVALID_OBSERVATION'),project:()=>({effect:'none',detail:null}),replay:'pure-read-only'};
   const observed=await child.node(node,{key},{knowledge,current:()=>revision===rev});if(observed.status!=='COMPLETE')return observed;
   state[key]=observed.value.duration;revision++;trace.at(-1).observation=observed.value.duration;
  }return stop('UNKNOWN','POLICY_LIMIT');
 },verify);return {...out,trace,reads};
}
const direct=await policy({base:4,cap:10,a:2,b:2},{a:2,b:2}),high=await policy({base:4,cap:10,a:null,b:null},{a:8,b:2}),low=await policy({base:4,cap:10,a:null,b:null},{a:2,b:2});
for(const b of [direct,high,low])assert.equal(b.result.status,'COMPLETE',JSON.stringify(b));assert.deepEqual(direct.trace.map(x=>x.action),['direct-within']);assert.deepEqual(high.trace.map(x=>x.action),['read-a','direct-exceeds']);assert.deepEqual(low.trace.map(x=>x.action),['read-a','read-b','direct-within']);assert.deepEqual(high.trace[0].features,low.trace[0].features);assert.notDeepEqual(high.trace[1].features,low.trace[1].features);assert.deepEqual([direct.reads,high.reads,low.reads],[0,1,2]);
const abstainRole=m.createPolicyRole(bm,contract(x=>x,()=>true));const abstain=await simple(abstainRole,bm,{features:[0,0,0],offered:['direct-within']});assert.equal(abstain.result.status,'UNKNOWN');
const badRole=m.createOperatorRole(op,contract(x=>x,()=>false));const bad=await simple(badRole,op,[.3,.4,.5,.6]);assert.equal(bad.result.status,'REJECT');
const stale=await sessionRun(child=>A.run(child,req(op,[.3,.4,.5,.6]),()=>false));assert.equal(stale.result.status,'UNKNOWN');
const budget=await sessionRun(child=>A.run(child,req(op,[.3,.4,.5,.6]),()=>true),()=>ok(undefined),0);assert.notEqual(budget.result.status,'COMPLETE');
const result={status:'ACTUAL_FIVE_ROLE_WORKFLOW_WITNESSES_PASS',roles:{A:a,B:{direct,high,low},C:c,D:{d0,d8},E:e},negative:{eReject,denied,abstain,bad,stale,budget},models:{A:op.identity,B:bm.identity,C:risk.identity,D:dm.identity,E:em.identity},priorDDisposition:drow.priorDisposition,notes:'D uses actual learned demand forecast plus explicit deterministic inventory conservation under hypothetical action; not independently learned state transition or business quality. C uncertainty uncalibrated. E not hard guard. No training.'};
writeFileSync(output,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({status:result.status,roles:Object.keys(result.roles),negative:Object.fromEntries(Object.entries(result.negative).map(([k,v])=>[k,v.result.status])),policy:[direct.trace.map(x=>x.action),high.trace.map(x=>x.action),low.trace.map(x=>x.action)],d:[d0.result.value.value,d8.result.value.value]}));
