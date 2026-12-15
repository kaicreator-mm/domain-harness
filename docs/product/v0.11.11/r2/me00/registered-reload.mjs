import assert from 'node:assert/strict';import{readFileSync,writeFileSync}from'node:fs';import{pathToFileURL}from'node:url';
const root=new URL('./',import.meta.url);const rows=JSON.parse(readFileSync(new URL('registered-recovered.json',root)));const output=[];
for(const row of rows){const mod=await import(new URL(row.runtime.path,root));const a=mod.loadModel(new URL(row.artifact.path,root),row.artifact.sha256);let input;
 if(a.schema==='dm1-tabular-model/v1'||a.schema==='dm1-tabular-extended/v1')input=a.config.features.map(k=>k.startsWith('action_')?+(k==='action_MONITOR'):0.25);
 else if(a.schema==='dm1-set-ranking/v1')input={candidates:[{id:'a',eligible:true,quality:.3,load:.5,capacity:.6},{id:'b',eligible:true,quality:.7,load:.1,capacity:.9},{id:'blocked',eligible:false,quality:.2,load:.2,capacity:.2}]};
 else if(a.schema==='dm1-temporal-risk/v1')input={history:[{signal:.2,load:.4},{signal:.8,load:.6},{signal:.1,load:.9}],length:2};
 else if(a.schema==='dm1-topology-dependency/v1')input={nodes:[{id:'a',signal:.2,candidate:true,eligible:true},{id:'b',signal:.9,candidate:true,eligible:true},{id:'c',signal:.5,candidate:false,eligible:false}],edges:[['a','c'],['c','b']]};
 else throw Error(a.schema);
 assert.equal(a.config.route,row.route);
 const y=mod.predict(a,input);assert(typeof y==='number'?Number.isFinite(y):Object.values(y).length>0&&Object.values(y).every(Number.isFinite));assert.deepEqual(mod.predict(a,input),y);
 output.push({...row,schema:a.schema,objective:a.config.objective,features:a.config.features??null,technicalInput:input,observedOutput:y,status:'EXACT_ORIGINAL_RUNTIME_RELOAD_PASS'});
}
writeFileSync(new URL('registered-reload-result.json',root),JSON.stringify({status:'ORIGINAL_RUNTIME_RECOVERABILITY_PASS_NOT_ELEMENT',rows:output,modelCount:output.length,routeCount:new Set(output.map(x=>x.route)).size,modelTraining:0,protectedReferenceRead:false,qualification:false},null,2)+'\n');
console.log('RELOAD_PASS',output.length,new Set(output.map(x=>x.route)).size);
