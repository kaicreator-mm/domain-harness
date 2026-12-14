import assert from 'node:assert/strict';
import fs from 'node:fs';
import {inspectResponseEnvelope as inspect} from './r55-er01-response-preflight.mjs';
const options=JSON.parse(fs.readFileSync(new URL('./r55-er01-runtime-options.json',import.meta.url)));
assert.equal(options.providers.length,4);
assert.equal(options.dispatch,false);assert.equal(options.accountAuthority,'UNKNOWN');
assert.equal(options.qualification,'NOT_VALIDATED');
for(const p of options.providers){assert(p.sources.every(x=>x.startsWith('https://')));assert(p.identity&&p.failure&&p.modelOptions.length)}
const valid=x=>Object.keys(x).length===1&&Number.isSafeInteger(x.quantity)&&x.quantity>=1&&x.quantity<=5;
const good={status:'COMPLETE',text:'{"quantity":2}'};
const cases=[
 [null,valid,'INVALID_ENVELOPE'],
 [{...good,status:'REFUSED'},valid,'REFUSED'],
 [{...good,status:'INCOMPLETE'},valid,'NONCOMPLETE'],
 [{...good,status:'ERROR'},valid,'NONCOMPLETE'],
 [{...good,status:'UNKNOWN'},valid,'NONCOMPLETE'],
 [{...good,text:'   '},valid,'EMPTY_CONTENT'],
 [{...good,text:'{"quantity":'},valid,'INVALID_JSON'],
 [{...good,text:'[]'},valid,'INVALID_OBJECT'],
 [{...good,text:'null'},valid,'INVALID_OBJECT'],
 [good,null,'NO_LOCAL_VALIDATOR'],
 [{...good,text:'{"quantity":6}'},valid,'LOCAL_VALIDATION_FAILED'],
 [{...good,text:'{"quantity":2,"extra":true}'},valid,'LOCAL_VALIDATION_FAILED'],
 [good,()=>{throw Error('validation failed')},'LOCAL_VALIDATION_FAILED'],
 [good,async()=>true,'ASYNC_OR_GENERATOR_VALIDATOR'],
 [good,()=>Promise.resolve(true),'ASYNC_VALIDATOR_RESULT'],
 [good,()=>Promise.reject(new Error('rejected async validation')),'ASYNC_VALIDATOR_RESULT'],
 [good,function*(){yield true},'ASYNC_OR_GENERATOR_VALIDATOR'],
 [good,()=>({then(){throw Error('must not assimilate thenable')}}),'LOCAL_VALIDATION_FAILED']
];
for(const [x,v,reason] of cases)assert.deepEqual(inspect(x,v),{status:'STOP',reason,dispatch:false,retry:false,qualification:'NOT_VALIDATED'});
assert.deepEqual(inspect(good,valid),{status:'LOCAL_CANDIDATE_ONLY',dispatch:false,retry:false,qualification:'NOT_VALIDATED'});
let invoked=false;
assert.equal(inspect(good,async()=>{invoked=true;throw Error('must not invoke')}).reason,'ASYNC_OR_GENERATOR_VALIDATOR');
assert.equal(invoked,false);
await new Promise(resolve=>setImmediate(resolve));
console.log(JSON.stringify({status:'OFFLINE_CONTRACT_PREFLIGHT_PASS',providerRecords:4,negativeFixtures:cases.length,positiveFixtures:1,newProviderCalls:0,qualification:'NOT_VALIDATED'}));
