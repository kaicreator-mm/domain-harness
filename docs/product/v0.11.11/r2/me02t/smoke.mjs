import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,sep} from 'node:path';
import {pathToFileURL} from 'node:url';
import {spawnSync} from 'node:child_process';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
const [rootDir,entry,output]=process.argv.slice(2);
const root=resolve(rootDir)+sep,imp=p=>import(pathToFileURL(resolve(p)).href),m=await imp(entry);
const read=p=>JSON.parse(readFileSync(root+p)),bytes=p=>readFileSync(root+p),sha=b=>createHash('sha256').update(b).digest('hex');
const pre='examples/evolution/decision-model/',base=pre+'r5_1-training/';
const inventory=read('registered-reload-result.json'),supplemental=read('supplemental-result.json');
for(const r of inventory.rows.filter(r=>r.schema.startsWith('dm1-tabular')))assert.equal(sha(bytes(r.runtime.path)),r.runtime.sha256);
for(const r of supplemental.rows.filter(r=>r.group==='BR05')){assert.equal(sha(bytes(r.runtime.path)),r.runtime.sha256);assert.equal(sha(bytes(r.source.path)),r.source.sha256);}
assert.equal(sha(bytes('curve-source.json')),'186a11657a13ebe222cd867d926ea5c158d3245577268933996ee8e0d3489cc4');
const runtime=await imp(root+base+'tabular_runtime.mjs'),extended=await imp(root+base+'extended-tabular/extended_runtime.mjs'),legacy=await imp(root+pre+'r5-dm1-models.mjs');
const limits={requestBytes:16384,responseBytes:2048,timeoutMs:1500,artifactBytes:1048576,runtimeBytes:1048576,workUnits:8192};
const factories={linear:m.createLinearModelElement,logistic:m.createLinearModelElement,tree:m.createDecisionTreeModelElement,rf:m.createRandomForestModelElement,gbdt:m.createGBDTModelElement,mlp:m.createMLPModelElement};
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const ok=value=>({status:'COMPLETE',value});
const rows=[],seen=new Set();
const make=(a,schema,architecture,width,scope,recipe,extra={})=>{
 const artifactSha256=sha(a),identity={id:architecture+'-'+artifactSha256.slice(0,16),revision:'1',architecture,schema,scope,recipe,artifactSha256,runtimeSha256:m.tabularRuntimeSha256()};
 return {identity,limits,artifact:a,featureWidth:width,...extra};
};
async function run(el,input){
 const session=new StandardWorkflowSession({maxCalls:12,maxSteps:24,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:2000000,maxEvents:120,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:80}});
 const r=await session.run(root=>root.child(0,child=>el.infer(child,{identity:el.identity,factsRef:'technical-fixture',planRef:'native-guard',input},()=>true)),{goal:'model technical witness',requiredKnowledge:[],terminalReads:0,validate:()=>ok(undefined)});
 assert.equal(r.status,'COMPLETE',JSON.stringify(r));assert(session.executionFlow().records.filter(x=>x.kind==='decision').length>=2);return r.value;
}
async function test(a,schema,arch,width,scope,recipe,inputs,predict,source){
 const c=make(a,schema,arch,width,scope,recipe),digest=c.identity.artifactSha256;
 if(seen.has(digest))return;seen.add(digest);
 const el=factories[arch](c),results=[];
 for(const x of inputs){const expected=predict(x),actual=await run(el,x);assert.equal(actual.kind,'prediction');assert.equal(actual.value,expected,recipe+' '+digest);results.push({input:x,expected,actual:actual.value});}
 rows.push({source,identity:el.identity,featureWidth:width,results});
}
const registered=read('registered-reload-result.json').rows.filter(r=>r.schema.startsWith('dm1-tabular'));
for(const r of registered){
 const a=bytes(r.artifact.path);assert.equal(sha(a),r.artifact.sha256);
 const old=r.schema==='dm1-tabular-model/v1'?runtime:extended;
 const model=old.loadModel(root+r.artifact.path,r.artifact.sha256),w=r.features.length;
 await test(a,r.schema,r.route,w,r.scopeId,r.recipeRow,[r.technicalInput,Array(w).fill(0),Array.from({length:w},(_,i)=>i/7)],x=>old.predict(model,x),r.artifact);
}
const extra=read('supplemental-result.json');
for(const r of extra.rows.filter(r=>r.group==='P07')){
 const a=bytes(r.source.path),model=runtime.loadModel(root+r.source.path,r.source.sha256),w=model.config.features.length;
 assert.equal(sha(a),r.source.sha256);
 await test(a,model.schema,model.config.route,w,r.scopeId,'P07-feedback', [Array(w).fill(.25),Array(w).fill(0)],x=>runtime.predict(model,x),r.source);
}
const inputs=Object.fromEntries(extra.rows.filter(r=>r.group==='BR05').map(r=>[r.selector.kind,r.technicalInput]));
async function legacyTest(asset,source,scope,expectedSha){
 const a=Buffer.from(JSON.stringify(asset));if(expectedSha)assert.equal(sha(a),expectedSha);
 const v=inputs[asset.kind],legal=legacy.legal(asset.kind,v),xs=asset.route==='logistic-risk'||asset.route.startsWith('demand-')?[legacy.base(asset.kind,v)]:legal.map(action=>legacy.features(asset.kind,v,action,asset.pooled));
 const arch=asset.model.type==='boost'?'gbdt':asset.model.type;
 await test(a,asset.schema,arch,xs[0].length,scope,asset.route,xs,x=>legacy.predict(asset.model,x),source);
}
for(const r of extra.rows.filter(r=>r.group==='BR05')){
 const s=read(r.source.path).scopes.find(s=>s.kind===r.selector.kind),asset=s.assets.find(a=>a.route===r.selector.route).asset;
 await legacyTest(asset,r.source,r.scopeId,r.extractedAssetSha256);
}
for(const s of read('curve-source.json').scopes){const a=s.candidates.find(c=>c.asset.schema).asset;await legacyTest(a,{path:'curve-source.json',selector:s.kind},'r5.dm1.'+s.kind+'/v1');}
assert.equal(sha(bytes('remaining-reload/r4-source.mjs')),'278ac9f6a9ba6264633395a8cbd3e8c5a693e4a5ae421e23f47af5e07930b7ad');
const oldSource=bytes('remaining-reload/r4-source.mjs').toString(),dot=oldSource.slice(oldSource.indexOf('const dot='),oldSource.indexOf('function build(')),forward=oldSource.slice(oldSource.indexOf('function forward('),oldSource.indexOf('function choices(')),f=new Function('m','x','D',dot+forward+'return forward(m,x).score;');
for(const [file,arch] of [['linear.json','linear'],['mlp32.json','mlp']]){
 const a=bytes('remaining-reload/'+file),model=JSON.parse(a);await test(a,'r4-hdw/v1',arch,28,'workshop.forecast-evidence-policy/v1','R4', [Array(28).fill(0),Array.from({length:28},(_,i)=>(i%5)/5)],x=>f(model,x,28),{path:'remaining-reload/'+file});
}
for(const file of ['direct-policy.json','policy-v2.json']){
 const a=bytes('remaining-reload/'+file),c=make(a,'dm1-b-exposed-duration-cap-tree/v1','tree',3,'workshop-bounded-policy','R1-CART'),el=m.createCartPolicyModelElement(c),model=JSON.parse(a),offered=model.labels;
 const cases=[{features:[0,0,0],offered},{features:[1,1,1],offered},{features:[0,1,1],offered},{features:[0,0,0],offered:['direct-within']}],results=[];
 const runner=file==='direct-policy.json'?'direct-runner.mjs':'replacement-runner.mjs';
 assert.equal(sha(bytes('remaining-reload/'+runner)),file==='direct-policy.json'?'6c34c1611037ece800dc9262809e5b84501e36261d3b7a5258da8be1b706efc8':'a0f585025f7ef2adbc52d1d704efc91f0354f2a8db76305a0ba748bbfbe4261c');
 for(const x of cases){const old=spawnSync(process.execPath,[root+'remaining-reload/'+runner,sha(a),file],{input:JSON.stringify({context:{features:x.features},candidates:x.offered.map(id=>({id}))}),encoding:'utf8',timeout:3000});assert.equal(old.status,0,old.stderr);const y=JSON.parse(old.stdout),expected=y.kind==='choice'?{kind:'prediction',value:y.candidateId}:{kind:'abstain'};const actual=await run(el,x);assert.deepEqual({...actual},expected);results.push({input:x,expected,actual});}
 seen.add(c.identity.artifactSha256);rows.push({identity:el.identity,source:{path:'remaining-reload/'+file},results});
}
const tr=registered.find(r=>r.route==='tree'),bad=JSON.parse(bytes(tr.artifact.path));bad.params.trees[0].left[0]=0;bad.params.trees[0].right[0]=0;const bb=Buffer.from(JSON.stringify(bad));
assert.throws(()=>m.createDecisionTreeModelElement(make(bb,tr.schema,'tree',tr.features.length,tr.scopeId,'invalid-cycle')));
assert.equal(rows.length,44);assert.equal(seen.size,44);
const first=registered[0],a=bytes(first.artifact.path),c=make(a,first.schema,first.route,first.features.length,first.scopeId,first.recipeRow);
assert.throws(()=>factories[first.route]({...c,featureWidth:1}));
assert.throws(()=>factories[first.route]({...c,limits:{...limits,workUnits:1}}),/TABULAR_WORK_LIMIT/);
assert.throws(()=>factories[first.route]({...c,identity:{...c.identity,artifactSha256:'0'.repeat(64)}}),/SPECIALIZED_IDENTITY/);
const result={status:'TABULAR_NATIVE_WORKFLOW_RAW_PARITY_PASS',models:rows.length,calls:rows.reduce((s,r)=>s+r.results.length,0),registered:registered.length,architectures:[...new Set(rows.map(r=>r.identity.architecture))],rows,negativeChecks:4,limits:'Legacy raw architecture operator parity, not full legacy policy/optimizer composition; domain role composition remains ME03/ME04. No quality or production claim.'};
writeFileSync(output,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({status:result.status,models:result.models,calls:result.calls,architectures:result.architectures,negativeChecks:result.negativeChecks}));
