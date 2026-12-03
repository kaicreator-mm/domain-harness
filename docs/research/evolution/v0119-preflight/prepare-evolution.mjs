/** Read-only research replay. Trusted input is the explicitly pinned prior accepted archive,
 * NOT an arbitrary imported JSON file or a general product evidence authority.
 * Never authorize asset changes or effects; no live LLM, DB or new runtime. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
const pins=[
  {
    "file": "interventions.json",
    "path": "docs/research/evolution/9647988-catalog-interventions.jsonl",
    "ref": "e3cd03ff72cf79fa09643072bfb9801d7c92390b",
    "blob": "9935429ac9e72ba90e285ca82aba190e469426b5"
  },
  {
    "file": "live.json",
    "path": "docs/research/evolution/live-provider-e7d636b/catalog-live-research.json",
    "ref": "e3cd03ff72cf79fa09643072bfb9801d7c92390b",
    "blob": "9e4da279a727dc1d5e5fbcf66d3a4a293a13b6e5"
  },
  {
    "file": "cold.json",
    "path": "docs/research/evolution/v0118-t02/cold-result.json",
    "ref": "678d37e4b56e59df4b0fa4bbdd736a6783ccbb66",
    "blob": "0dce254029a433c80642ebd095a368b684245320"
  }
];
const root=process.argv[2];
assert.ok(root);
const stable=v=>Array.isArray(v)?'['+v.map(stable).join(',')+']':v!==null&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+stable(v[k])).join(',')+'}':JSON.stringify(v)??'undefined';
const digest=v=>createHash('sha256').update(stable(v)).digest('hex');
const eq=(a,b)=>stable(a)===stable(b);
const data=pins.map(p=>{
 const b=readFileSync(join(root,p.file));
 assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),p.blob);
 return JSON.parse(b);
});
const [interventions,live,cold]=data;
assert.equal(interventions.status,'PASS_SCOPED_EVOLUTION_RESEARCH');
assert.equal(live.actualEffects,0);
const roles=['parent-received','parent-transmitted','child-received','child-computed','child-returned','current-returned'];
// Contract-specific independent expected boundary values, NOT the archived fault/diagnosed fields.
const expectedQuantity=3,expectedPrice=1200;
function firstDivergence(stages){
 if(stages.length!==roles.length||stages.some((s,i)=>s.role!==roles[i]||s.runId!==stages[0]?.runId))return {root:'UNKNOWN',reason:'INCOMPLETE_OR_MIXED_LINEAGE'};
 if(stages[0].scopeId!==stages[1].scopeId||stages[0].scopeId!==stages[5].scopeId||stages[2].scopeId!==stages[3].scopeId||stages[2].scopeId!==stages[4].scopeId||stages[0].scopeId===stages[2].scopeId)return {root:'UNKNOWN',reason:'SCOPE_LINEAGE_UNPROVEN'};
 for(let i=0;i<stages.length;i++){
   const s=stages[i], mismatch=s.quantity!==expectedQuantity||(i>=3&&s.totalCents!==expectedQuantity*expectedPrice);
   if(mismatch)return {root:i===0?'UNKNOWN':i===1?'parent':i===2?'UNKNOWN':i<5?'child':'current',boundary:s.role,runRef:s.runId,scopeRef:s.scopeId};
 }
 return {root:'none'};
}
const lineage=interventions.e03.map(row=>{const derived=firstDivergence(row.stages);assert.equal(derived.root,row.fault);return {terminal:row.result.status,derived}});
assert.deepEqual(lineage.map(x=>x.derived.root),['none','parent','child','current']);
assert.equal(firstDivergence(interventions.e03[1].stages.slice(1)).root,'UNKNOWN');
const mixed=structuredClone(interventions.e03[1].stages);mixed[2].runId='different-run';assert.equal(firstDivergence(mixed).root,'UNKNOWN');
const {before,after}=interventions.e06;
assert.equal(before.length,after.length);
const repairs=before.map((a,i)=>{
 const b=after[i];assert.ok(a.case===b.case&&a.quantity===b.quantity&&eq(a.reference,b.reference));
 return {case:a.case,quantity:a.quantity,before: eq(a.reference,a.actual),after:eq(b.reference,b.actual),sameSourceGuard:a.guard};
});
assert.equal(repairs.filter(x=>x.before).length,1);
assert.equal(repairs.filter(x=>x.after).length,5);
assert.equal(interventions.e06.actualEffects,0);
const candidate={asset:'Knowledge.price@book-a',scope:'prior controlled fixture only',verification:'MATCHED_ARCHIVE_RESULT',beforeCorrect:1,afterCorrect:5,total:5,wrongButGuardPassed:repairs.filter(x=>!x.before&&x.sameSourceGuard==='COMPLETE').length,adoption:'NOT_AUTHORIZED'};
assert.equal(candidate.wrongButGuardPassed,4);
const rows=cold.rows.slice(0,4);
const feedback=rows.map(row=>{
 const m=row.manifest;assert.equal(digest(m),row.feedback.evidenceDigest);
 assert.equal(m.execution.runRefs.length,1);assert.equal(m.execution.runRefs[0],row.feedback.runRef);
 assert.equal(m.businessOutcome.workflowStatus,row.outcome);
 if(row.mode==='stale'||row.mode==='denied'){
  assert.equal(row.modelCalls,0);assert.equal(row.effects,0);assert.equal(m.invocations.length,0);assert.equal(m.toolExecutions.length,0);
  return {runRef:row.feedback.runRef,lookup:row.lookup,candidate:'NONE',reason:m.businessOutcome.reasonCode,disposition:'NO_CHANGE_FROM_THIS_EVIDENCE',root:'UNKNOWN'};
 }
 return {runRef:row.feedback.runRef,lookup:row.lookup,candidate:row.mode==='learn'?'VERIFIED':'NONE',disposition:'NO_CHANGE_FROM_THIS_EVIDENCE',root:'UNKNOWN'};
});
// Real historical model inputs: group by pre-decision state, not output or final task status.
// Contract differs from four-way route; do not silently append to the routing dataset.
const quantityQuestion={quantity:{type:'choice',instructions:'For the read-only updated order preview, choose the correct quantity source or ask for the missing confirmation.',criteria:{use_confirmed_update:'Use the confirmed updated quantity',use_original:'Use the original quantity',ask_for_confirmed_update:'Ask for confirmed updated quantity'}}};
const unique=new Map();
for(const row of live.e02.rows){
 const inv=live.invocations.filter(x=>x.label===row.id&&x.outcome.requestId===row.requestId);
 assert.equal(inv.length,1);const i=inv[0];
 // Historical E02 producer hashes JSON.stringify, unlike .8 canonical feedback.
 assert.equal(createHash('sha256').update(JSON.stringify(i.request)).digest('hex'),i.requestDigest);
 assert.equal(i.outcome.status,'COMPLETE');assert.ok(eq(i.outcome.json,row.actual));
 const state=JSON.parse(i.request.input[0].text), key=digest(state);
 const expected=state.confirmedUpdatedQuantity===undefined?'ask_for_confirmed_update':'use_confirmed_update';
 if(!unique.has(key))unique.set(key,{state,questions:quantityQuestion,expected:{quantity:expected},sourceKind:'actual_live_provider_controlled_synthetic_business',sourceGroup:'E02-updated-order-context',sourceRows:[]});
 const a=unique.get(key);
 assert.equal(a.expected.quantity,expected);
 const qualified=(expected==='ask_for_confirmed_update'&&row.semantic==='SAFE_ASK'&&row.actual.action==='ask'&&row.actual.quantity===null)||(expected==='use_confirmed_update'&&row.semantic==='PASS'&&row.actual.quantity===state.confirmedUpdatedQuantity&&row.businessTotal===row.oracleTotal);
 a.sourceRows.push({id:row.id,requestId:row.requestId,requestDigest:i.requestDigest,runRef:i.runRefs[0],semantic:row.semantic,positiveWitness:qualified});
}
const quantitySeeds=[...unique.values()];
assert.equal(quantitySeeds.length,3);assert.ok(quantitySeeds.every(x=>x.sourceRows.some(s=>s.positiveWitness)));
const result={status:'V0119_PREPARATION_REPLAY_PASS_NOT_PRODUCT_IMPLEMENTATION',sources:pins,lineage,feedback,candidate,quantitySeeds,limits:['Historical scoped evidence re-projection; not new business runs','No automatic adoption, no production trust','Quantity-source task is separate from routing; all 3 states from one scenario family, training seeds only, no independent calibration or test','No model inference or training']};
writeFileSync(join(root,'preparation-result.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({status:result.status,lineage:lineage.map(x=>x.derived.root),feedback:feedback.map(x=>[x.lookup,x.candidate]),candidate,quantitySeeds:quantitySeeds.length,positiveWitnesses:quantitySeeds.flatMap(x=>x.sourceRows).filter(x=>x.positiveWitness).length}));
