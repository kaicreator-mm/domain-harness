import fs from 'node:fs';import assert from 'node:assert/strict';import {executeD0} from './pilot64-d0-executor.mjs';import {requireCandidatePurpose} from './candidate-admission.mjs';import {digest} from '../r52-dm2-compact/compact.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
requireCandidatePurpose('INSPECT_CANDIDATE');
const manifest=read('full-semantic-review-01.json'),ids=manifest.inspection.candidateIds.filter(x=>x.includes('-train-'));
assert.equal(ids.length,18);
const source=new Map(read('pilot-01-inputs.json').filter(r=>r.split==='train').map(r=>[r.id,r]));
const outcomes=[];
for(const id of ids){const r=source.get(id);assert(r&&r.split==='train');const x=executeD0(r.task,r.hostWorld);assert.equal(x.taskDigest,digest(r.task));outcomes.push({id,family:r.family,caseDigest:digest(r),...x});}
const counts=Object.fromEntries([...new Set(outcomes.map(x=>x.status))].map(k=>[k,outcomes.filter(x=>x.status===k).length]));
const receipt={schema:'dh-r55-pilot64-d0-train-inspection/v1',status:'TRAIN_CANDIDATE_OUTPUT_INSPECTION_ONLY_NO_SCORE',cases:18,counts,actualHostExecutions:outcomes.filter(x=>x.host!==null).length,nativeCalls:outcomes.reduce((n,x)=>n+x.nativeCalls,0),modelCalls:0,referenceComparison:'NOT_RUN',devScored:0,heldout:'NOT_READ',dispatch:false,outcomes};
fs.writeFileSync(new URL('pilot64-d0-train-inspection.json',import.meta.url),JSON.stringify(receipt,null,2)+'\n');
console.log(JSON.stringify({...receipt,outcomes:undefined}));
