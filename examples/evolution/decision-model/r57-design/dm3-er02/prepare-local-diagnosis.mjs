import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {readLocalPreparation} from './read-local-preparation.mjs';
const read=n=>fs.readFileSync(new URL(n,import.meta.url));
const sha=b=>createHash('sha256').update(b).digest('hex');
const reg=read('./local-scope-register.json'),dag=fs.readFileSync('docs/product/DomainHarness_v0.11.10_TASK_DAG.json'),receipt=read('../dm3-er01-transition.json');
const s=JSON.parse(reg).scopes.find(s=>s.contract.purpose==='DIAGNOSIS');
assert.equal(readLocalPreparation(dag,reg,receipt,{scopeId:s.scopeId,contractDigest:s.contractDigest,stage:'LOCAL_DATA_OR_IMPLEMENTATION_PREPARATION',externalCall:false,studentRelease:false,production:false,heldoutAccess:false,blockedOperation:false,deniedOperationOverlap:false}).status,'LOCAL_PREPARATION_CONTRACT_VALID');
const ref='e3cd03ff72cf79fa09643072bfb9801d7c92390b';
const raw=execFileSync('git',['show',ref+':docs/research/evolution/live-provider-e7d636b/catalog-live-research.json'],{maxBuffer:16*1024*1024});
assert.equal(sha(raw),'af46436808de88419a1eef3143fc04c196dd5bfb2e5c55cf8c1cb96f899b6b87');
const a=JSON.parse(raw);
assert.equal(a.synthetic,true);
const pick=id=>{
 const row=a.e02.rows.find(r=>r.id===id),call=a.invocations.find(r=>r.label===id);
 assert(row&&call&&row.requestId);
 const input=JSON.parse(call.request.input[0].text);
 return {id,input,system:call.request.system,actual:row.actual,expected:row.expected,semantic:row.semantic,requestId:row.requestId};
};
const before=pick('prompt-before'),after=pick('prompt-after'),missing=pick('context-omitted'),restored=pick('context-restored');
const pair=(x,y)=>{
 const keys=[...new Set([...Object.keys(x.input),...Object.keys(y.input)])];
 const changedFacts=keys.filter(k=>JSON.stringify(x.input[k])!==JSON.stringify(y.input[k])).sort();
 const systemChanged=x.system!==y.system;
 return {ids:[x.id,y.id],changedFacts,systemChanged,observed:[x.actual,y.actual],semantics:[x.semantic,y.semantic]};
};
const p1=pair(before,after),p2=pair(missing,restored);
assert.deepEqual(p1.changedFacts,[]);assert.equal(p1.systemChanged,true);
assert.deepEqual(p2.changedFacts,['confirmedUpdatedQuantity']);assert.equal(p2.systemChanged,false);
function attribute(pair){
 if(!Array.isArray(pair.changedFacts)||typeof pair.systemChanged!=='boolean'||!Array.isArray(pair.semantics)||pair.semantics.length!==2)return 'UNKNOWN';
 if(pair.semantics[1]!=='PASS')return 'UNKNOWN';
 if(pair.systemChanged&&pair.changedFacts.length===0&&pair.semantics[0]==='REJECT')return 'PROMPT_INTERVENTION_SUPPORTED';
 if(!pair.systemChanged&&pair.changedFacts.length===1&&pair.changedFacts[0]==='confirmedUpdatedQuantity'&&pair.semantics[0]==='SAFE_ASK')return 'CONTEXT_INTERVENTION_SUPPORTED';
 return 'UNKNOWN';
}
const results=[p1,p2].map(p=>({...p,locus:attribute(p)}));
assert.equal(results[0].locus,'PROMPT_INTERVENTION_SUPPORTED');
assert.equal(results[1].locus,'CONTEXT_INTERVENTION_SUPPORTED');
const negatives=[{...p1,changedFacts:['confirmedUpdatedQuantity']},{...p1,systemChanged:false},{...p1,semantics:['REJECT','REJECT']},{...p2,systemChanged:true},{...p2,changedFacts:['originalQuantity']},{...p2,changedFacts:undefined},{...p2,semantics:['PASS','PASS']}];
assert(negatives.every(x=>attribute(x)==='UNKNOWN'));
console.log(JSON.stringify({schema:'dh-r57-er02-local-diagnosis-preparation/v1',status:'ARCHIVED_INTERVENTION_COMPARISON_LOCAL_PREPARATION_ONLY',scopeId:s.scopeId,contractDigest:s.contractDigest,source:{head:ref,sha256:sha(raw)},results,counts:{matchedInterventions:2,supportedLocalLoci:2,ambiguousOrUnsupportedNegativeControls:negatives.length,unsupportedModelAttribution:0,newRepairClaims:0},modelAttribution:'UNKNOWN_NO_CONTROLLED_ALTERNATIVE_MODEL',limits:['Only four published non-heldout archive rows selected; no new provider calls or replay of a model.','Observed matched interventions support scoped prompt/context attribution, not statistical causal proof or general model capability.','Local comparator asserts observed contrast, not an independent evaluation, actual repair or full native workflow.','ER02 original applicability and aggregate closure unchanged; no external or production authority.'],dispatch:false,qualification:false,newModelCalls:0,newFit:0},null,2));
