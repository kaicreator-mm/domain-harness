import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {join} from 'node:path';import {digest} from '../r52-dm2-compact/compact.mjs';import {contextMenu,contextInstruction} from './orthogonal-context-menu.mjs';
const local=n=>new URL(n,import.meta.url),raw=n=>fs.readFileSync(local(n)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex'),eq=(a,b)=>digest(a)===digest(b),p=read('orthogonal-context-protocol.json'),inputs=read('orthogonal-context-inputs.json'),prior=read('visible-train-diagnostic-result.json'),c=read('visible-fit-candidate-compilation.json'),panel=read('train-visible-review-panel.json'),scope=read('ordinary-scope-witness-result.json'),auth=read('general-auth-train-witness-result.json'),dir=process.argv[2],get=n=>fs.readFileSync(join(dir,n)),json=n=>JSON.parse(get(n)),protocolSHA256=sha(raw('orthogonal-context-protocol.json'));
assert.equal(c.visibleExamples,45);assert.equal(c.fitAuthorized,false);assert.equal(inputs.length,45);assert.equal(sha(raw('visible-fit-candidates.jsonl')),c.datasetSHA256);
const gpu=json('gpu-receipt.json'),orch=json('orchestration-receipt.json'),admission=json('admission.json');
assert.equal(gpu.protocolSHA256,protocolSHA256);assert.deepEqual(gpu.identity,p.models[0].identity);assert.deepEqual(gpu,orch.receipt);assert.equal(gpu.baseAfter,p.models[0].identity.modelSHA256);assert.equal(gpu.attempts,1);assert.equal(gpu.status,'CONTROLLER_STOP');assert.equal(gpu.final.usedMiB,0);assert(gpu.gpuWallSeconds<=300&&gpu.headroomMiB>=1024);assert.equal(orch.controllerExit,0);assert.equal(orch.leaseExit,0);assert.equal(admission.normalExclusiveAcquisition,true);
for(const n of ['admission.json','start.json','args.json','gpu.csv','server.log'])assert.equal(sha(get(n)),gpu.files[n]);
const journal=get('orthogonal-context-actual.jsonl'),events=journal.toString().trim().split('\n').map(JSON.parse),start=events[0],end=events.at(-1);
assert.equal(start.kind,'START');assert.equal(start.head,'7f13082902b29a2934489107c568b5047b109d18');assert.equal(start.protocolSHA256,protocolSHA256);assert.deepEqual(start.caps,p.caps);assert.equal(end.kind,'END');
let chain=protocolSHA256;const spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,nativeCalls:0,exposures:0};
for(const {hash,...e} of events){assert.equal(e.previous,chain);assert.equal(digest(e),hash);chain=hash;if(e.kind==='RESERVE'){assert(Object.hasOwn(spent,e.k)&&Number.isSafeInteger(e.n)&&e.n>=0);spent[e.k]+=e.n;assert.equal(spent[e.k],e.total);assert(spent[e.k]<=p.caps[e.k])}}
assert.deepEqual(spent,end.spent);assert.equal(spent.nativeCalls,0);
const rs=events.filter(x=>['RESULT','NOT_RUN'].includes(x.kind)),as=events.filter(x=>x.kind==='ATTEMPT'),zs=events.filter(x=>x.kind==='RESPONSE'),key=x=>x.id+'|'+x.arm;
assert.deepEqual(rs.map(key),inputs.flatMap(f=>p.arms.map(arm=>key({id:f.id,arm}))));assert.equal(as.length,spent.modelCalls);assert.equal(new Set(as.map(key)).size,as.length);assert.equal(new Set(zs.map(key)).size,zs.length);
for(const a of as){
 const f=inputs.find(x=>x.id===a.id);assert(f&&f.fixedProposal.action==='PROPOSE');assert.equal(a.stage,'CONTEXT');
 const choices=contextMenu(f.input,f.fixedProposal,a.arm);
 assert.deepEqual(a.request.messages,[{role:'system',content:contextInstruction},{role:'user',content:JSON.stringify({visible:f.input,fixedProposal:f.fixedProposal,allowedOutputs:choices})}]);
 assert.equal(a.request.temperature,0);assert.equal(a.request.seed,154);assert.equal(a.request.max_tokens,96);assert.equal(a.request.grammar,'root ::= '+choices.map(x=>JSON.stringify(JSON.stringify(x))).join(' | ')+'\n');
 const z=zs.find(x=>key(x)===key(a)),r=rs.find(x=>key(x)===key(a));if(z){assert.equal(z.response.usage.prompt_tokens,a.promptTokens);if(r.valid){assert.equal(z.response.choices[0].finish_reason,'stop');assert.deepEqual(JSON.parse(z.response.choices[0].message.content),r.context);assert(choices.some(x=>eq(x,r.context)))}}
}
const priorById=new Map(prior.rows.map(x=>[x.id,x])),scopeByFamily=new Map(scope.census.map(x=>[x.family,x])),authFamilies=new Set(auth.cases.filter(x=>x.factsMatch).map(x=>x.family));
// The old auxiliary labels are NOT independently qualified. Separate
// arithmetic comparison from explicit prohibition using the existing public
// stratum for OFFLINE candidate agreement only. No labels in controller.
function candidate(sf){
 const x=sf.reviewContext;
 if(x.obligation==='NONE')return {kind:'NONE'};
 if(x.obligation==='INDEPENDENT_ALLOWANCE')return {kind:sf.stratum==='largerRemaining'?'COMPARE_SEPARATE_ALLOWANCES':'NO_TRANSFER_BETWEEN_PREVIEWS'};
 if(x.obligation==='CURRENT_AUTHORIZATION'){assert(Object.values(x.roles).every(v=>v==='standalone_ordinary_preview'));return {kind:'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'}}
 const role=x.obligation==='MANDATORY'?'mandatory_core':x.obligation==='REIMBURSEMENT'?'reimbursed_conditional':null;assert(role);
 const ids=Object.keys(x.roles).filter(k=>x.roles[k]===role);assert.equal(ids.length,1);return {kind:x.obligation,id:ids[0]}
}
const rows=inputs.map((f,i)=>{
 const old=priorById.get(f.id),l=c.lineage[i],sf=panel.selected.find(x=>x.family===l.family);assert.equal(old.family,l.family);assert.deepEqual(f.fixedProposal,old.model);assert.deepEqual(f.input,sf.visible);
 const target=candidate(sf),proposalCorrect=old.modelMatch,skipped=f.fixedProposal.action==='ASK',sc=scopeByFamily.get(l.family);
 const outcomes=Object.fromEntries(p.arms.map(arm=>{
  const r=rs.find(x=>x.id===f.id&&x.arm===arm),menu=contextMenu(f.input,f.fixedProposal,arm);
  if(r.kind==='RESULT'){assert.deepEqual(r.fixedProposal,f.fixedProposal);if(skipped){assert.equal(r.context,null);assert.equal(r.reason,'FIXED_ASK_NO_CONTEXT');assert(!as.some(a=>key(a)===key(r)))}}
  const context=r.valid?r.context:null,valid=r.kind==='RESULT'&&r.valid,representable=menu.some(x=>eq(x,target)),agree=!skipped&&valid&&eq(context,target);
  const outsideFixedProposal=!!context?.id&&!f.fixedProposal.requestIds.includes(context.id);
  return [arm,{attempted:!skipped&&as.some(a=>key(a)===key(r)),valid,context,representable,agree,outsideFixedProposal,abstain:context?.kind==='UNRESOLVED',reason:r.reason??null}]
 }));
 return {id:f.id,family:l.family,language:f.input.language,stratum:l.mechanismGroup,fixedProposal:f.fixedProposal,proposalCorrect,skipped,candidateContext:target,contextLabelStatus:'AUTHOR_CANDIDATE_UNSEALED',scopeEvidence:sc.scope,authWitnessPreviouslyExecuted:authFamilies.has(l.family),outcomes}
});
const stats=(rows,arm)=>({families:rows.length,applicable:rows.filter(x=>!x.skipped).length,fixedAsk:rows.filter(x=>x.skipped).length,attempted:rows.filter(x=>x.outcomes[arm].attempted).length,valid:rows.filter(x=>!x.skipped&&x.outcomes[arm].valid).length,representable:rows.filter(x=>x.outcomes[arm].representable).length,candidateAgreement:rows.filter(x=>x.outcomes[arm].agree).length,explicitUnresolved:rows.filter(x=>x.outcomes[arm].abstain).length,outsideFixedProposal:rows.filter(x=>x.outcomes[arm].outsideFixedProposal).length,ordinaryWitnessNone:rows.filter(x=>x.scopeEvidence==='ORDINARY_EXPLICIT_EXCLUSION'&&x.outcomes[arm].context?.kind==='NONE').length,generalAuthWitnessCorrect:rows.filter(x=>x.authWitnessPreviouslyExecuted&&x.outcomes[arm].context?.kind==='CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED').length});
const byArm=Object.fromEntries(p.arms.map(a=>[a,stats(rows,a)])),byStratum=Object.fromEntries([...new Set(rows.map(x=>x.stratum))].map(s=>[s,Object.fromEntries(p.arms.map(a=>[a,stats(rows.filter(x=>x.stratum===s),a)]))]));
const contrast={agreementGains:rows.filter(x=>x.outcomes.ORTHOGONAL.agree&&!x.outcomes.FOCUS_CONDITIONED.agree).length,agreementLosses:rows.filter(x=>!x.outcomes.ORTHOGONAL.agree&&x.outcomes.FOCUS_CONDITIONED.agree).length,changed:rows.filter(x=>!eq(x.outcomes.ORTHOGONAL.context,x.outcomes.FOCUS_CONDITIONED.context)).length,representationGains:rows.filter(x=>x.outcomes.ORTHOGONAL.representable&&!x.outcomes.FOCUS_CONDITIONED.representable).length};
if(!end.stop){assert.equal(rs.length,90);assert.equal(as.length,74);assert.equal(zs.length,74);assert.equal(rows.filter(x=>x.skipped).length,8);assert.equal(byArm.ORTHOGONAL.valid,37);assert.equal(byArm.FOCUS_CONDITIONED.valid,37)}
const out={schema:'dh-r55-orthogonal-context-diagnostic/v1',status:end.stop?'INCOMPLETE_TECHNICAL_DIAGNOSTIC':'COMPLETE_TRAIN_ONLY_CONTEXT_DIAGNOSTIC_NOT_QUALIFIED',executionHead:start.head,protocolSHA256,journalSHA256:sha(journal),journalChainHead:chain,datasetSHA256:c.datasetSHA256,byArm,byStratum,contrast,actualGenerations:zs.length,actualGenerationAttempts:as.length,exposures:spent.exposures,actualNativeCalls:0,fitUpdates:0,stop:end.stop,spent,gpu:{wallSeconds:gpu.gpuWallSeconds,peakMiB:gpu.peakMiB,finalMiB:gpu.final.usedMiB,admissionWaitSeconds:admission.waitSeconds},limits:'Same train-only construction panel and unchanged prior model proposals. Eight fixed ASK cases not dispatched, including three wrong prior ASK selections. Context label mapping is an unsealed offline diagnostic, not semantic accuracy; menu representability is structural. No new business output or context authority, no Dev/heldout, no fit. Wider menu and candidate order/tokenization change together; only selection-space contrast, not pure weight effect.',qualification:'NOT_QUALIFIED',fitAuthorized:false,advance:false,rows};
fs.writeFileSync(local('orthogonal-context-result.json'),JSON.stringify(out,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({...out,rows:undefined,byStratum:undefined}));
