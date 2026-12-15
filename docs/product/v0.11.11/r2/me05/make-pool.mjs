import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {gzipSync} from 'node:zlib';
import {join,resolve} from 'node:path';
const [source,tabular,relational,temporal,queue,out]=process.argv.slice(2),root=resolve(source);
const read=p=>JSON.parse(readFileSync(p)),bytes=p=>readFileSync(join(root,p)),sha=b=>createHash('sha256').update(b).digest('hex'),blob=b=>createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');
const registered=read(join(root,'registered-reload-result.json')).rows,supp=read(join(root,'supplemental-result.json')).rows,known=new Map(),hist='2c183f5c41436f9d66708796cab246e54585647c',r1='7e926806980ee39be9303fba6e95a52152de1319';
function add(b,source){const h=sha(b);if(!known.has(h))known.set(h,{b,source});}
for(const r of registered){const b=bytes(r.artifact.path);assert.equal(sha(b),r.artifact.sha256);assert.equal(blob(b),r.artifact.blob);add(b,{...r.artifact,ref:r.artifact.head,extraction:'exact-file'});}
for(const r of supp.filter(r=>r.group==='BR05')){const b=bytes(r.source.path);assert.equal(sha(b),r.source.sha256);assert.equal(blob(b),r.source.blob);const a=Buffer.from(JSON.stringify(JSON.parse(b).scopes.find(x=>x.kind===r.selector.kind).assets.find(x=>x.route===r.selector.route).asset));assert.equal(sha(a),r.extractedAssetSha256);add(a,{...r.source,ref:hist,selector:r.selector,extraction:'JSON.stringify exact selected asset'});}
for(const r of supp.filter(r=>r.group==='P07')){const b=bytes(r.source.path);assert.equal(sha(b),r.source.sha256);assert.equal(blob(b),r.source.blob);add(b,{...r.source,ref:hist,extraction:'exact-file'});}
const curve=bytes('curve-source.json');assert.equal(blob(curve),'a44232a9cf123db16f502f1a4e8ce70c7a92e046');
for(const r of JSON.parse(curve).scopes){const a=Buffer.from(JSON.stringify(r.candidates.find(x=>x.asset.schema).asset));add(a,{path:'examples/evolution/decision-model/r5-dm1-br04a-learning-curve.json',ref:hist,blob:blob(curve),sha256:sha(curve),selector:{kind:r.kind,firstCandidateWithAssetSchema:true},extraction:'JSON.stringify exact selected asset'});}
const rem=[['linear.json','examples/evolution/decision-model/r4-small-dm1/linear.json',hist],['mlp32.json','examples/evolution/decision-model/r4-small-dm1/mlp32.json',hist],['direct-policy.json','docs/product/v0.11.11/m01/direct-feedback-technical/policy.json',r1],['policy-v2.json','docs/product/v0.11.11/m01/capability-replacement/policy-v2.json',r1]];
for(const [f,path,ref] of rem){const b=bytes('remaining-reload/'+f);add(b,{path,ref,blob:blob(b),sha256:sha(b),extraction:'exact-file'});}
assert.equal(known.size,56);
const entries=[];
function include(identity,featureWidth,input,expected,provenance='RECOVERED_ORIGINAL'){
 const a=known.get(identity.artifactSha256);assert(a);assert.equal(sha(a.b),identity.artifactSha256);
 entries.push({identity,...(featureWidth?{featureWidth}:{}),provenance,source:a.source,bytes:a.b.length,input,expected});
}
for(const r of read(tabular).rows){const x=r.results[0],cart=r.identity.schema==='dm1-b-exposed-duration-cap-tree/v1';include(r.identity,r.featureWidth??(cart?3:undefined),x.input,cart?x.expected:{kind:'prediction',value:x.expected});}
for(const file of [relational,temporal])for(const r of read(file).rows){const x=registered.find(a=>a.artifact.sha256===r.identity.artifactSha256).technicalInput;assert.equal(sha(JSON.stringify(x)),r.calls[0].inputDigest);include(r.identity,undefined,x,{kind:'prediction',value:r.calls[0].expected});}
const qr=read(join(queue,'fit-receipt.json')),qe=read(join(queue,'eval-result.json'));
for(const [i,r] of qr.models.entries()){const b=readFileSync(join(queue,r.artifact)),identity=qe.models[i];assert.equal(sha(b),r.sha256);assert.equal(identity.artifactSha256,r.sha256);add(b,{path:'examples/evolution/v01111/dm1/domains/queue/'+r.artifact,ref:'453c76042bebdb74579f966f15456686cc899c0f',blob:blob(b),sha256:sha(b),extraction:'exact-file'});const a=JSON.parse(b),x=[.2,.6,.4,.3,1,0,0],t=a.params.trees[0];let j=0;while(t.left[j]!==-1)j=Math.fround(x[t.feature[j]])<=t.threshold[j]?t.left[j]:t.right[j];include(identity,7,x,{kind:'prediction',value:t.value[j]},'NEW_COMPATIBLE_REPLACEMENT');}
assert.equal(entries.length,58);assert.equal(new Set(entries.map(e=>e.identity.artifactSha256)).size,58);
const data=Buffer.from(JSON.stringify(Object.fromEntries([...known].map(([h,v])=>[h,v.b.toString('utf8')])))),compressed=gzipSync(data,{level:9}),base64=compressed.toString('base64'),parts=[];
mkdirSync(out,{recursive:true});for(let i=0;i<base64.length;i+=16000){const part=base64.slice(i,i+16000),name='weights-'+String(parts.length+1).padStart(2,'0')+'.b64';writeFileSync(join(out,name),part+'\n');parts.push({name,bytes:part.length,sha256:sha(part)});}
const manifest={schema:'dh-dm1-model-only-pool/v1',status:'SCOPED_RESEARCH_PORTABLE_MODEL_ASSETS',sourceHead:'453c76042bebdb74579f966f15456686cc899c0f',historicalKnown:58,historicalRecovered:56,replacementAssets:2,available:58,originalUnrecovered:[{scope:'r5.2.dm1.queue-allocation/v1',families:24,artifactSha256:'50b0d8dc9b694312b864b970a00c6d9b3d98070963e5df59e1e6ea757e64e37c',status:'HOLD_UNRECOVERED',replacement:qe.models[0].artifactSha256},{scope:'r5.2.dm1.queue-allocation/v1',families:48,artifactSha256:'a02558259bbf4867ec8290e9fb66220f46aaec0208bf75e3af414499e02a92a3',status:'HOLD_UNRECOVERED',replacement:qe.models[1].artifactSha256}],bundle:{encoding:'gzip-json-utf8-string-map-base64',rawBytes:data.length,rawSha256:sha(data),compressedBytes:compressed.length,compressedSha256:sha(compressed),parts},entries,limitations:['Data-only weights and synthetic technical parity inputs, not protected reference, training corpus, or business qualification.','Original missing identities remain HOLD; substitutes are new weights.','Use exact runtime hashes for this build; a runtime change requires fresh parity receipt. No automatic adoption.']};
writeFileSync(join(out,'manifest.json'),JSON.stringify(manifest,null,2)+'\n');
console.log(JSON.stringify({assets:entries.length,rawBytes:data.length,compressedBytes:compressed.length,parts:parts.length,manifestSha256:sha(readFileSync(join(out,'manifest.json')))}));
