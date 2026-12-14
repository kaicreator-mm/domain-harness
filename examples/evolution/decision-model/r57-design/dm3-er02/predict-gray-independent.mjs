import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {localGrayAdapter} from './local-gray-adapter.mjs';
const read=n=>fs.readFileSync(new URL(n,import.meta.url));
const sha=b=>createHash('sha256').update(b).digest('hex');
const input=read('./independent-reference/gray-independent-inputs.json');
assert.equal(sha(input),'ceff0f3e4f19be214c7b8d1ede97895bf716553c9ecf9833c9f3064a8b5db783');
assert.equal(sha(read('./local-gray-adapter.mjs')),'a9ebe6d8c844aa8ac7c2bbdb082309202ae771799a6f4163450765b17c19f8a1');
const d=JSON.parse(input);
assert.equal(d.rows.length,64);assert.equal(new Set(d.rows.map(x=>x.id)).size,64);
const methods=['always-ask','literal','scoped'];
const predictions=Object.fromEntries(methods.map(method=>[method,d.rows.map(row=>{
 assert(Object.keys(row.input).every(k=>['text','confirmedUpdatedQuantity','allowedActions'].includes(k)));
 const x=method==='always-ask'?{result:{action:'ask',quantity:null},externalCalls:0,effects:0}:localGrayAdapter(row.input,{method});
 assert.equal(x.externalCalls,0);assert.equal(x.effects,0);
 return {id:row.id,...x.result};
})]));
console.log(JSON.stringify({schema:'dh-r57-gray-input-only-predictions/v1',status:'PREDICTIONS_FROZEN_BEFORE_REFERENCE_READ',sourceSeal:'55021ee5703d26f08d2ca1aa644f722cc9b51a23',inputSha256:sha(input),methodSha256:sha(read('./local-gray-adapter.mjs')),predictions,externalCalls:0,effects:0,dispatch:false,qualification:false},null,2));
