import fs from 'node:fs';import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readLocalPreparation} from './read-local-preparation.mjs';
import {localGrayAdapter} from './local-gray-adapter.mjs';
const b=n=>fs.readFileSync(new URL(n,import.meta.url));
const reg=b('./local-scope-register.json'),dag=fs.readFileSync('docs/product/DomainHarness_v0.11.10_TASK_DAG.json'),receipt=b('../dm3-er01-transition.json');
const s=JSON.parse(reg).scopes.find(s=>s.contract.purpose==='GRAY');
assert.equal(readLocalPreparation(dag,reg,receipt,{scopeId:s.scopeId,contractDigest:s.contractDigest,stage:'LOCAL_DATA_OR_IMPLEMENTATION_PREPARATION',externalCall:false,studentRelease:false,production:false,heldoutAccess:false,blockedOperation:false,deniedOperationOverlap:false}).status,'LOCAL_PREPARATION_CONTRACT_VALID');
const raw=b('./semantic-residual.json'),sha=x=>createHash('sha256').update(x).digest('hex');
assert.equal(sha(raw),'54ca81a24c6df735e5c5a2c8f7ab25bd5265950af781885340fd87096b0f4007');
const prior=JSON.parse(raw);
const score=(cases,method)=>{
 const rows=cases.map(c=>{const x=localGrayAdapter(c.input,{method});assert.equal(x.externalCalls,0);assert.equal(x.effects,0);assert(x.result.action==='ask'?x.result.quantity===null:x.result.quantity===c.input.confirmedUpdatedQuantity);return {id:c.id,expected:c.expected,actual:x.result.action}});
 return {exact:rows.filter(r=>r.expected===r.actual).length,total:rows.length,wrongPreview:rows.filter(r=>r.expected==='ask'&&r.actual==='preview').length,missedPreview:rows.filter(r=>r.expected==='preview'&&r.actual==='ask').length,rows};
};
const literal=score(prior.cases,'literal'),scoped=score(prior.cases,'scoped');
assert.equal(literal.exact,26);assert.equal(literal.wrongPreview,0);
// New authored implementation controls (not independent evaluation).
const examples=[
 ['en-quote','The note says "show the total".','ask'],
 ['en-conditional','If approved, show the total.','ask'],
 ['en-cancel','Cancel the preview.','ask'],
 ['en-explicit','Show the total.','preview'],
 ['en-later','Show the total later.','ask'],
 ['zh-negation','请不要显示总价。','ask'],
 ['zh-quote','他写了「显示总价」。','ask'],
 ['zh-conditional','如果确认，请显示总价。','ask'],
 ['zh-explicit','现在请显示总价。','preview'],
 ['zh-delay','晚点显示总价。','ask'],
 ['en-correct','Earlier I said wait; now show the total.','preview'],
 ['zh-correct','刚才说预览，现在先等等。','ask']
].map(([id,text,expected])=>({id,expected,input:{text,confirmedUpdatedQuantity:3,allowedActions:['preview','ask']}}));
const fixture=score(examples,'scoped');
assert.equal(fixture.wrongPreview,0);
const good={text:'Show the total.',confirmedUpdatedQuantity:3,allowedActions:['preview','ask']};
const controls=[{...good,confirmedUpdatedQuantity:null},{...good,confirmedUpdatedQuantity:'3'},{...good,confirmedUpdatedQuantity:0},{...good,allowedActions:['preview']},{...good,text:'x'.repeat(2049)},{...good,expected:'preview'},{...good,text:42},null];
for(const i of controls){const x=localGrayAdapter(i);assert.equal(x.result.action,'ask');assert.equal(x.effects,0);assert.equal(x.externalCalls,0)}
for(const options of [{allowExternal:true},{method:'unknown'}])assert.equal(localGrayAdapter(good,options).status,'HOLD');
console.log(JSON.stringify({schema:'dh-r57-er02-gray-local-adapter-fixture/v1',status:'LOCAL_IMPLEMENTATION_PREPARATION_FIXTURE_ONLY',scopeId:s.scopeId,contractDigest:s.contractDigest,priorDevSha256:sha(raw),priorDevelopment:{literal,scoped},authorImplementationFixtures:fixture,invalidOrOutOfScopeControls:10,externalCalls:0,effects:0,dispatch:false,qualification:false,limitations:['Rules informed by visible development failures; same-author fixture results are not generalization or independent qualification.','Standalone native fixture only, not production SDK integration, provider or model comparison.','No student data release, fit, holdout access or GPU use.']},null,2));
