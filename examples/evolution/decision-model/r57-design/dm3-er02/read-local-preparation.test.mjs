import fs from 'node:fs';import assert from 'node:assert/strict';
import {readLocalPreparation as read} from './read-local-preparation.mjs';
const b=n=>fs.readFileSync(new URL(n,import.meta.url));
const dag=fs.readFileSync('docs/product/DomainHarness_v0.11.10_TASK_DAG.json'),reg=b('./local-scope-register.json'),receipt=b('../dm3-er01-transition.json');
let positive=0,noUse=0,negative=0;
for(const s of JSON.parse(reg).scopes){
 const q={scopeId:s.scopeId,contractDigest:s.contractDigest,stage:'LOCAL_DATA_OR_IMPLEMENTATION_PREPARATION',externalCall:false,studentRelease:false,production:false,heldoutAccess:false,blockedOperation:false,deniedOperationOverlap:false};
 const x=read(dag,reg,receipt,q);assert.equal(x.dispatch,false);assert.equal(x.qualification,false);assert.equal(x.authority,'NONE');
 if(s.contract.need==='NOT_APPLICABLE'){assert.equal(x.status,'NO_USE_LOCAL_SCOPE_ONLY');noUse++}else{assert.equal(x.status,'LOCAL_PREPARATION_CONTRACT_VALID');positive++}
 for(const [a,r,e,p] of [[Buffer.concat([dag,Buffer.from(' ')]),reg,receipt,q],[dag,Buffer.concat([reg,Buffer.from(' ')]),receipt,q],[dag,reg,Buffer.concat([receipt,Buffer.from(' ')]),q],[dag,reg,receipt,{...q,blockedOperation:true}],[dag,reg,receipt,{...q,deniedOperationOverlap:undefined}],[dag,reg,receipt,{...q,externalCall:true}],[dag,reg,receipt,{...q,heldoutAccess:true}],[dag,reg,receipt,{...q,studentRelease:true}],[dag,reg,receipt,{...q,production:true}],[dag,reg,receipt,{...q,scopeId:'wrong'}]]){const z=read(a,r,e,p);assert.equal(z.status,'HOLD');assert.equal(z.dispatch,false);negative++}
}
console.log(JSON.stringify({status:'ER02_LOCAL_PREPARATION_READBACK_PASS',positive,noUse,negative,dispatch:false,qualification:false}));
