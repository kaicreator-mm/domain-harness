import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {exportInventory} from './l01-export-inventory.mjs';
const [refs,out]=process.argv.slice(2);
const load=p=>JSON.parse(fs.readFileSync(new URL(p,import.meta.url)));
const profiles=load('./model-profiles.json'),native=load('./native-execution-profiles.json');
function read(pin){const b=fs.readFileSync(refs+'/'+pin.blob);const blob=createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex');assert.equal(blob,pin.blob);return {blob,json:JSON.parse(b)}}
const r=exportInventory(profiles,native,read);
assert.equal(r.rows.length,7);assert.equal(r.excluded.length,1);assert.equal(new Set(r.rows.map(x=>x.bundleIdentityDigest)).size,7);
assert(r.rows.every(x=>!x.dispatch&&!x.adoption&&x.qualification==='NOT_QUALIFIED'&&x.rollback.requiresCurrentQualifiedSelection));
assert(r.rows.every(x=>x.adapterSHA256!==r.excluded[0].adapterSHA256));
const n=structuredClone(native);n.profiles[0].autoBos=true;n.profiles[0].identity.modelSHA256='0'.repeat(64);assert.throws(()=>exportInventory(profiles,n,read),/NATIVE_PROFILE/);
const n2=structuredClone(native);n2.profiles[0].autoBos=true;const r2=exportInventory(profiles,n2,read);assert.notEqual(r.rows[0].bundleIdentityDigest,r2.rows[0].bundleIdentityDigest);assert.equal(r.rows[2].bundleIdentityDigest,r2.rows[2].bundleIdentityDigest);
assert.throws(()=>exportInventory(profiles,native,p=>({...read(p),blob:'0'.repeat(40)})),/RECEIPT_PIN/);
assert.throws(()=>exportInventory(profiles,native,p=>{const x=read(p);if(x.json.actual?.pins)x.json.actual.pins.serverSha256='0'.repeat(64);return x}),/SERVER/);
assert.throws(()=>exportInventory(profiles,native,p=>{const x=read(p);if(x.json.status==='TECH_PASS')x.json.actual.baseSHAAfter='0'.repeat(64);return x}),/BASE/);
assert.throws(()=>exportInventory(profiles,native,p=>{const x=read(p);if(x.json.fit?.finals)x.json.fit.finals[0].zero.pass=false;return x}),/BRANCH_ZERO_OR_CAL/);
fs.writeFileSync(out,JSON.stringify(r,null,2)+'\n');console.log('RESULT '+JSON.stringify(r));console.log('CHECKS=11');
