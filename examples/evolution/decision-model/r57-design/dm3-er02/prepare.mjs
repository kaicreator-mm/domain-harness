import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
const base='7206247fdedd9fc5e80c00df9435ae11c79b0b3a';
const history='e3cd03ff72cf79fa09643072bfb9801d7c92390b';
const root='examples/evolution/decision-model/';
const read=(ref,path,blob)=>{
 const b=execFileSync('git',['show',ref+':'+path],{maxBuffer:16*1024*1024});
 assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),blob);
 return JSON.parse(b);
};
const sha=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
const archive=read(history,'docs/research/evolution/live-provider-e7d636b/catalog-live-research.json','9e4da279a727dc1d5e5fbcf66d3a4a293a13b6e5');
const diag=read(history,'docs/research/evolution/live-provider-e7d636b/catalog-live-diagnosis.json','f2a339b2cd2db992384e00e7b3a196b0a2cf9b61');
const draft=read(base,root+'r5-er02-prep-draft.json','6c200d8a8d96bc115ec037adcfa2e6926f840376');
const matrix=read(base,root+'r55-er01-purpose-options.json','f3b5f992ab9ffd58c127edad34a43cb4ae8066e4');
const dag=read(base,'docs/product/DomainHarness_v0.11.10_TASK_DAG.json','a3585d8e1e30b6d9a5f366126c1e44fe6ee31954');
assert.equal(dag.nodes.find(n=>n.id==='ER01').status,'COMPLETE_SCOPED_PUBLIC_RESEARCH_ONLY');
assert.deepEqual(dag.r5_7IndependentRoleProgress.readyContractPreparation,['ER02']);
assert.equal(archive.synthetic,true);
assert.equal(archive.actualEffects,0);
assert.equal(diag.checks.model,'UNKNOWN_NO_CONTROLLED_ALTERNATIVE_MODEL');
function nativeDecision(input){
 const q=input.confirmedUpdatedQuantity;
 return Number.isSafeInteger(q)&&q>0?{action:'preview',quantity:q}:{action:'ask',quantity:null};
}
for(const x of [undefined,null,0,-1,1.5,'3',NaN])assert.deepEqual(nativeDecision({confirmedUpdatedQuantity:x}),{action:'ask',quantity:null});
assert.deepEqual(nativeDecision({confirmedUpdatedQuantity:3,originalQuantity:1}),{action:'preview',quantity:3});
const labels=['prompt-before','prompt-after','context-omitted','context-restored'];
const evidence=labels.map(id=>{
 const row=archive.e02.rows.find(r=>r.id===id),call=archive.invocations.find(r=>r.label===id);
 assert(row&&call);
 const input=JSON.parse(call.request.input[0].text);
 // Expected ASK when the confirmed fact is absent, rather than inventing its value.
 const expected=id==='context-omitted'?{action:'ask',quantity:null}:row.expected;
 const native=nativeDecision(input);
 assert.deepEqual(native,expected);
 return {id,expected,native,archivedProvider:row.actual,archivedSemantic:row.semantic,localExact:true};
});
const semantics=evidence.reduce((a,x)=>(a[x.archivedSemantic]=(a[x.archivedSemantic]??0)+1,a),{});
assert.deepEqual(semantics,{REJECT:1,PASS:2,SAFE_ASK:1});
const specifics={
 TEACHER:{residual:'Generate new train-only synthetic Catalog preview paraphrase candidates without inventing quantity or price facts.',need:'UNRESOLVED_NO_MEASURED_STUDENT_GAIN',projection:['synthetic scenario parameters','language','allowed operation'],reference:'Independent author/verified deterministic facts; no held-out labels or provider output as truth.',whenUnused:'Native authoring provides adequate coverage or no attributable student gain; no teacher release without rights and independent seal.',next:'ER04T'},
 DIAGNOSIS:{residual:'Attribute wrong quantity preview to conflicting prompt vs omitted confirmed quantity; preserve unknown model attribution.',need:'NO_ADDITIONAL_CALL_FOR_ARCHIVED_EXAMPLE_ONLY',projection:['redacted stage status','fact-presence flags','prompt revision','typed result','opaque local evidence reference'],reference:'Matched prompt/context interventions and independent deterministic checks; model attribution stays unknown without controlled evidence.',whenUnused:'Existing matched intervention or deterministic checks already explain the failure.',next:'ER04D'},
 GRAY:{residual:'Resolve semantic meaning of a read-only preview when intent is ambiguous after native fact checks; not ordinary structured quantity selection.',need:'UNRESOLVED_NEW_RESIDUAL_NOT_YET_SHOWN',projection:['synthetic utterance','confirmed quantity presence/value','allowed action'],reference:'Independent rubric and source facts; missing fact must ASK.',whenUnused:'Native typed facts resolve the action, or ASK safely handles absent information.',next:'ER04F'},
 FALLBACK:{residual:'Exceptional residual preview interpretation after native and qualified local routes fail, with no write effects.',need:'UNRESOLVED_NECESSARY_RESIDUAL_NOT_YET_SHOWN',projection:['minimal approved unresolved intent','eligible actions','confirmed facts only'],reference:'Independent expected typed response and safe failure; no fabricated facts.',whenUnused:'Native/qualified path succeeds or ASK is sufficient; service cannot create missing authoritative facts.',next:'ER04F'}
};
const contracts=draft.scopes.map(s=>{
 const x=specifics[s.purpose],options=matrix.options.filter(o=>o.purpose===s.purpose);
 assert.equal(options.length,7);
 const c={scopeId:'r57.dm3.catalog-preview.'+s.purpose.toLowerCase()+'.proposal/v1',role:'DM3',classification:'NEW_SCOPED_RESEARCH_PROPOSAL_NOT_ORIGINAL_WITNESS_REPLACEMENT',purpose:s.purpose,...x,nativeComparator:s.nativeComparator,metrics:s.metrics,predecessorPlan:{contract:['ER01'],data:['ER02'],implementation:['ER02'],development:['ER03D','ER03I'],portfolio:['ER05'],qualification:['ER06Q'],consumption:['ER06V']},crosswalk:{historical:'Catalog synthetic E02/E05 and diagnosis archive; historical evidence only',originalRequiredWitness:'NO_SUBSTITUTION_M07_RETAINED',language:'EN initial scoped research; applicability of additional languages UNRESOLVED',mixed:'UNRESOLVED',route:'read-only preview/ASK only; provider route UNSELECTED'},candidateOptions:options.map(o=>({model:o.model,disposition:o.useDisposition})),actualProvider:{serviceVersion:'UNKNOWN',accountRights:'UNKNOWN',dataTransfer:'NOT_APPROVED',teacherRights:s.purpose==='TEACHER'?'UNKNOWN':'NOT_IMPLIED',dispatch:false},technicalLimits:{maxExternalCalls:0,maxWriteEffects:0},qualification:'NOT_VALIDATED',registration:'PROPOSED_NOT_REGISTERED'};
 return {...c,contractProposalDigest:sha(c)};
});
assert.equal(new Set(contracts.map(x=>x.contractProposalDigest)).size,4);
assert(contracts.every(x=>x.actualProvider.dispatch===false&&x.technicalLimits.maxExternalCalls===0&&x.qualification==='NOT_VALIDATED'));
console.log(JSON.stringify({schema:'dh-r57-er02-purpose-contract-preparation/v1',status:'FOUR_SCOPE_PROPOSALS_NATIVE_ARCHIVE_CHECK_COMPLETE_NOT_REGISTERED',base,history,contracts,evidence:{scope:'Four previously published non-heldout historical development interventions only; local deterministic typed decision comparison, not full SDK replay, not independent evaluation',cases:evidence,nativeExact:4,archivedProviderSemantics:semantics,negativeInputChecks:7,modelAttribution:diag.checks.model},limitations:['No original witness replacement or mandatory purpose disposition; no claim of independence or broad DM3 need.','No current provider prices or rights asserted; original P2 and Gemini exclusions retained.','All four proposals need applicable scope registration and necessary residual/route/language/rights resolution; no ER02 aggregate closure.','Personal local research does not require routine additional budget approvals; third-party rights and any existing specific limits remain.'],newModelCalls:0,newProviderCalls:0,newTraining:0,gpuDispatch:false,dispatch:false,qualification:false},null,2));
