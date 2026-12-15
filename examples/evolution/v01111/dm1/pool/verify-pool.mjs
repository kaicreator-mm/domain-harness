import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {gunzipSync} from 'node:zlib';
import {join,resolve} from 'node:path';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import * as M from '@kaicreator/dh-ext-model';
const dir=resolve(process.argv[2]),read=p=>readFileSync(join(dir,p)),sha=b=>createHash('sha256').update(b).digest('hex');
const manifest=JSON.parse(read('manifest.json'));
assert.equal(manifest.schema,'dh-dm1-model-only-pool/v1');
assert.equal(manifest.historicalKnown,58);assert.equal(manifest.historicalRecovered,56);assert.equal(manifest.replacementAssets,2);assert.equal(manifest.available,58);
assert.equal(manifest.entries.length,58);assert.equal(manifest.originalUnrecovered.length,2);
const b=manifest.bundle;assert(b.parts.length>0&&b.parts.length<=32&&b.rawBytes<=2*1024*1024&&b.compressedBytes<=1024*1024);
const encoded=b.parts.map((p,i)=>{assert.equal(p.name,'weights-'+String(i+1).padStart(2,'0')+'.b64');const s=read(p.name).toString('ascii').trim();assert(s.length===p.bytes&&s.length<=16000&&sha(s)===p.sha256);return s;}).join('');
const compressed=Buffer.from(encoded,'base64');assert.equal(compressed.length,b.compressedBytes);assert.equal(sha(compressed),b.compressedSha256);
const raw=gunzipSync(compressed,{maxOutputLength:2*1024*1024});assert.equal(raw.length,b.rawBytes);assert.equal(sha(raw),b.rawSha256);const weights=JSON.parse(raw);
assert.equal(Object.keys(weights).length,58);assert.equal(new Set(manifest.entries.map(r=>r.identity.id)).size,58);
assert.equal(new Set(manifest.entries.map(r=>r.identity.artifactSha256)).size,58);
const original=manifest.entries.filter(r=>r.provenance==='RECOVERED_ORIGINAL'),replacement=manifest.entries.filter(r=>r.provenance==='NEW_COMPATIBLE_REPLACEMENT');
assert.equal(original.length,56);assert.equal(replacement.length,2);
for(const r of manifest.originalUnrecovered){assert.equal(r.status,'HOLD_UNRECOVERED');assert(!Object.hasOwn(weights,r.artifactSha256));assert(replacement.some(e=>e.identity.artifactSha256===r.replacement));}
const limits={requestBytes:32768,responseBytes:32768,timeoutMs:1500,artifactBytes:1048576,runtimeBytes:1048576,workUnits:524288};
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const ok=value=>({status:'COMPLETE',value});
function factory(i){
 if(i.schema==='dm1-b-exposed-duration-cap-tree/v1')return [M.createCartPolicyModelElement,M.tabularRuntimeSha256];
 if(i.schema==='dm1-set-ranking/v1')return [i.architecture==='mlp'?M.createSetMLPModelElement:M.createDeepSetsModelElement,M.relationalRuntimeSha256];
 if(i.schema==='dm1-topology-dependency/v1')return [M.createGNNModelElement,M.relationalRuntimeSha256];
 if(i.schema==='dm1-temporal-risk/v1')return [i.architecture==='gru'?M.createGRUModelElement:M.createTCNModelElement,M.temporalRuntimeSha256];
 return [{linear:M.createLinearModelElement,logistic:M.createLinearModelElement,tree:M.createDecisionTreeModelElement,rf:M.createRandomForestModelElement,gbdt:M.createGBDTModelElement,mlp:M.createMLPModelElement}[i.architecture],M.tabularRuntimeSha256];
}
const architectures=new Set(),schemas=new Set(),models=[];
for(const row of manifest.entries){
 const identity=row.identity,artifact=Buffer.from(weights[identity.artifactSha256],'utf8');assert.equal(artifact.length,row.bytes);assert.equal(sha(artifact),identity.artifactSha256);
 const [make,runtime]=factory(identity);assert.equal(typeof make,'function');assert.equal(runtime(),identity.runtimeSha256,'R2_RUNTIME_MISMATCH '+identity.id);
 const model=make({identity,artifact,limits,...(row.featureWidth?{featureWidth:row.featureWidth}:{})});
 const session=new StandardWorkflowSession({maxCalls:12,maxSteps:24,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:2000000,maxEvents:120,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:80}});
 const result=await session.run(root=>root.child(0,child=>model.infer(child,{identity,factsRef:'pool-technical-fixture',planRef:'pool-typed-guard',input:row.input},()=>true)),{goal:'actual installed pool reload',requiredKnowledge:[],terminalReads:0,validate:()=>ok(undefined)});
 assert.equal(result.status,'COMPLETE',identity.id+' '+JSON.stringify(result));assert.deepEqual(JSON.parse(JSON.stringify(result.value)),row.expected,identity.id);
 assert(session.executionFlow().records.filter(x=>x.kind==='decision').length>=2);
 architectures.add(identity.architecture==='logistic'?'linear':identity.architecture);schemas.add(identity.schema);
 models.push({id:identity.id,artifactSha256:identity.artifactSha256,runtimeSha256:identity.runtimeSha256,provenance:row.provenance});
}
assert.equal(architectures.size,9);
for(const f of ['createOperatorRole','createPolicyRole','createStateEstimationRole','createSimulationRole','createEvaluationRole'])assert.equal(typeof M[f],'function');
console.log(JSON.stringify({status:'R2_INSTALLED_ALL_58_MODEL_ASSETS_PASS',available:58,originalRecovered:56,originalKnown:58,replacements:2,originalUnrecovered:2,architectures:[...architectures],schemas:[...schemas],actualNativeCalls:58,manifestSha256:sha(read('manifest.json')),models,qualification:false}));
