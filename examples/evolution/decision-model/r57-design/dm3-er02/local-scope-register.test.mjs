import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
const canonical=x=>Array.isArray(x)?x.map(canonical):x!==null&&typeof x==='object'?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):x;
import {makeRegister,validateLocalPreparation as validate} from './local-scope-register.mjs';
const r=makeRegister();assert.equal(r.scopes.length,4);
assert.equal(new Set(r.scopes.map(s=>s.contractDigest)).size,4);
const request=s=>({scopeId:s.scopeId,contractDigest:s.contractDigest,stage:'LOCAL_DATA_OR_IMPLEMENTATION_PREPARATION',externalCall:false,studentRelease:false,production:false,heldoutAccess:false});
let positive=0,negative=0,noUse=0;
for(const s of r.scopes){
 const q=request(s),out=validate(s,q);
 if(s.contract.need==='NOT_APPLICABLE'){assert.equal(out.status,'NO_USE_LOCAL_SCOPE_ONLY');noUse++}
 else{assert.equal(out.status,'LOCAL_PREPARATION_CONTRACT_VALID');positive++}
 for(const patch of [{scopeId:'other'},{contractDigest:'wrong'},{stage:'DEVELOPMENT'},{externalCall:true},{studentRelease:true},{production:true},{heldoutAccess:true},{externalCall:undefined}]){
  const x=validate(s,{...q,...patch});assert.equal(x.status,'HOLD');assert.equal(x.dispatch,false);negative++;
 }
 const modified=structuredClone(s);modified.contract.versionRequired=true;
 assert.equal(validate(modified,q).status,'HOLD');negative++;
 modified.contractDigest=createHash('sha256').update(JSON.stringify(canonical(modified.contract))).digest('hex');
 assert.equal(validate(modified,request(modified)).reason,'UNREGISTERED_CONTRACT');negative++;
}
assert.deepEqual(r,JSON.parse(fs.readFileSync(new URL('./local-scope-register.json',import.meta.url))));
console.log(JSON.stringify({status:'LOCAL_SCOPE_CONTRACT_TEST_PASS',scopes:4,positive,negative,noUse,snapshotParity:true,dispatch:false,qualification:false}));
