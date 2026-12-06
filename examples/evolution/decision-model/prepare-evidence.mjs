import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
const digest=v=>contentFingerprint(v,65536);
const sha=b=>createHash('sha256').update(b).digest('hex');
const hex=(s,n)=>typeof s==='string'&&s.length===n&&/^[a-f0-9]+$/u.test(s);
const identity=v=>typeof v==='string'&&v.length>0;
const sourcePaths=['embedding-actual.json','embedding-context.json','laya-feedback.json'];
export function collect(root,pins){
 const states=new Map(),runs=new Set(),controls=[];
 for(const name of sourcePaths){
  const bytes=readFileSync(join(root,name));
  assert.equal(sha(bytes),pins[name],'ARCHIVE_PIN');
  const archive=JSON.parse(bytes);
  for(const row of archive.results){
   if(row.actualCalls===0){assert.ok(!row.evidence&&!row.feedback);controls.push({source:name,mode:row.mode,status:row.status});continue;}
   assert.equal(row.actualCalls,1);
   const e=row.evidence,f=row.feedback,o=e.observation,r=o.request;
   assert.equal(f.label,'UNLABELED');
   assert.ok(hex(e.sourceHead,40)&&hex(e.modelRevision,64)&&r.assetRefs.includes(e.sourceHead));
   assert.equal(e.runId,o.runId);assert.equal(e.flow.status,'complete');
   assert.equal(o.outcome.status,'COMPLETE');assert.deepEqual(o.outcome.value,e.returned);
   const projection={decisionId:r.decisionId,goal:r.goal,context:r.context,candidates:r.candidates};
   assert.deepEqual(projection,e.projection);
   assert.equal(f.requestDigest,digest(projection));assert.equal(f.factsDigest,digest(e.facts));assert.equal(f.evidenceDigest,digest(e));
   assert.ok(projection.candidates.length>=2&&projection.candidates.every(c=>identity(c.id)&&identity(c.definition)));
   assert.equal(new Set(projection.candidates.map(c=>c.id)).size,projection.candidates.length);
   const records=e.flow.records.filter(x=>x.runId===e.runId&&x.scopeId===o.scopeId&&x.kind==='decision'&&x.metadata?.rule===r.decisionId);
   const selected=records.filter(x=>x.phase==='selected'&&x.metadata.strategy===e.modelId&&x.metadata.strategyVersion===e.modelRevision);
   assert.equal(selected.length,1);const s=selected[0],m=s.metadata;
   assert.ok(identity(m.occurrenceRef));assert.equal(m.occurrenceRef,f.occurrenceRef);
   assert.equal(m.factsRef,r.factsRef);assert.equal(m.guardRef,r.planRef);assert.equal(m.version,r.revision);
   const choice=e.returned.kind==='choice'?e.returned.candidateId:'abstain';
   assert.ok(e.returned.kind==='abstain'||projection.candidates.some(c=>c.id===choice));
   assert.equal(records.filter(x=>x.phase==='verification'&&x.seq>s.seq&&x.metadata.occurrenceRef===m.occurrenceRef&&x.metadata.selected===choice&&x.metadata.outcomeStatus==='COMPLETE').length,1);
   if(o.guard?.status==='COMPLETE')assert.ok(e.flow.records.some(x=>x.runId===e.runId&&x.scopeId===o.scopeId&&x.kind==='decision'&&x.phase==='verification'&&x.metadata?.selected==='typed-preview'&&x.metadata.outcomeStatus==='COMPLETE'));
   assert.equal(f.domainValidation,o.guard===undefined?'NOT_REACHED':o.guard.status==='COMPLETE'?'PASSED':'FAILED');
   assert.equal(f.terminal,e.terminal.status);assert.equal(f.terminal,row.status);
   assert.equal(f.runRef,e.runId);assert.equal(f.sourceHead,e.sourceHead);assert.equal(f.modelRevision,e.modelRevision);assert.equal(f.modelId,e.modelId);assert.equal(f.choice,choice);assert.equal(f.decisionId,r.decisionId);assert.equal(f.decisionRevision,r.revision);
   assert.ok(!runs.has(f.occurrenceRef),'DUPLICATE_OCCURRENCE');runs.add(f.occurrenceRef);
   // Canonical candidate ordering deduplicates presentation permutations. Labels and post-outcome evidence remain outside input.
   const input={...projection,candidates:[...projection.candidates].sort((a,b)=>a.id.localeCompare(b.id,'en'))};
   const id=digest(input);
   const item=states.get(id)??{id,input,sourceFamily:'catalog-v0119-demo-preview',split:'unassigned',labelStatus:'UNLABELED',observations:[]};
   item.observations.push({source:name,sourceSha256:pins[name],sourceHead:e.sourceHead,runRef:f.runRef,occurrenceRef:f.occurrenceRef,modelId:f.modelId,modelRevision:f.modelRevision,originalChoice:choice,domainValidation:f.domainValidation,terminal:f.terminal,evidenceDigest:f.evidenceDigest});
   states.set(id,item);
  }
 }
 return {schema:'dh-decision-evidence/v1',scope:'actual historical model execution on synthetic business fixtures; not independently labeled',states:[...states.values()].sort((a,b)=>a.id.localeCompare(b.id,'en')),controls,observations:runs.size,supervisedLabels:0};
}
if(process.argv[2]){
 const [root,pinPath,out]=process.argv.slice(2);
 const result=collect(resolve(root),JSON.parse(readFileSync(pinPath)));
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify({status:'ACTUAL_ARCHIVE_EXTRACTION_PASS',states:result.states.length,observations:result.observations,controls:result.controls.length,supervisedLabels:0}));
}
