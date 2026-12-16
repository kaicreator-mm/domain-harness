import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {validateAsset,validateCatalog,assessUse,kinds} from './validate.mjs';
const c=JSON.parse(readFileSync(join(dirname(fileURLToPath(import.meta.url)),'reference-catalog.json')));
assert.deepEqual(validateCatalog(c),[]);
const byKind=Object.fromEntries(kinds.map(k=>[k,c.assets.filter(a=>a.kind===k).length]));
assert.equal(c.assets.length,91);assert.equal(byKind.model,60);assert(Object.values(byKind).every(n=>n>0));
const model=c.assets.find(a=>a.kind==='model'),hold=c.assets.find(a=>a.access.state==='HOLD'),grant=c.assets.find(a=>a.access.state==='HISTORICAL_VERIFICATION_ONLY'),plan=c.assets.find(a=>a.id==='r55-plan-air'),exposed=c.assets.find(a=>a.kind==='dataset'&&a.details.exposure==='EXPOSED');
const req=(a,purpose,extra={})=>({id:a.id,revision:a.revision,scope:a.scope,purpose,...extra});
let negatives=[];
function negative(name,a,mutate,error){const x=structuredClone(a);mutate(x);assert(validateAsset(x).includes(error),name);negatives.push(name);}
negative('bad artifact hash',model,x=>x.details.artifactSha256='bad','KIND_DETAILS');
negative('digest type coercion',model,x=>x.details.artifactSha256=[x.details.artifactSha256],'KIND_DETAILS');
negative('path traversal',model,x=>x.source.path='../hidden','SOURCE_PIN');
negative('unknown license asserted',model,x=>x.license.identifier='MIT','LICENSE');
negative('unjustified production claim',model,x=>x.qualification.state='PRODUCTION_QUALIFIED','QUALIFICATION');
negative('unjustified fit',grant,x=>x.access.purposes.push('fit'),'PURPOSE_ESCALATION');
negative('redistribution escalation',model,x=>x.access.purposes.push('redistribution'),'PURPOSE_ESCALATION');
negative('receipt missing',model,x=>x.access.receipt=null,'REPLAY_EVIDENCE_REQUIRED');
negative('hold promotion',hold,x=>x.qualification.state='TECHNICAL_ONLY','HOLD_STATE');
negative('train verification used for future',grant,x=>x.details.split='future','VERIFICATION_ONLY_TRAIN');
negative('mixed data payload',exposed,x=>{x.access={state:'TECHNICAL_REPLAY_REFERENCE',purposes:['metadata','technical-replay'],receipt:model.access.receipt};x.qualification={...model.qualification};},'MIXED_PAYLOAD');
negative('unsealed plan as blind',plan,x=>x.access.purposes.push('future-evaluation'),'PURPOSE_ESCALATION');
negative('unknown kind',model,x=>x.kind='__proto__','KIND');
negative('unknown metadata field',model,x=>x.permission='granted','ASSET_FIELDS');
const dup=structuredClone(c);dup.assets.push(model);assert(validateCatalog(dup).some(x=>x.endsWith('DUPLICATE_IDENTITY')));negatives.push('duplicate exact identity');
const cases=[
 [model,'technical-replay',{},'REQUIRES_INDEPENDENT_HOST_AUTHORIZATION'],
 [grant,'train-only-reuse-verification',{},'REQUIRES_INDEPENDENT_HOST_AUTHORIZATION'],
 [model,'metadata',{},'METADATA_ONLY'],
 [hold,'metadata',{},'METADATA_ONLY'],
 [hold,'technical-replay',{},'DENIED'],
 [model,'production-adoption',{},'DENIED'],
 [grant,'fit',{},'DENIED'],
 [grant,'redistribution',{},'DENIED'],
 [exposed,'future-evaluation',{},'DENIED'],
 [plan,'fit',{},'DENIED'],
 [model,'technical-replay',{scope:'other'},'DENIED'],
 [model,'technical-replay',{revision:'2'},'DENIED'],
];
for(const [a,p,extra,expected] of cases)assert.equal(assessUse(a,req(a,p,extra)).status,expected);
console.log(JSON.stringify({status:'DOMAIN_ASSET_CONTRACT_PASS',assets:c.assets.length,byKind,negativeCases:negatives.length,negatives,useBoundaryChecks:cases.length,authorizationGranted:false,payloadReads:0},null,2));
