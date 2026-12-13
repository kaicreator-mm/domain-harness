import fs from 'node:fs';
import assert from 'node:assert/strict';
import {readLocalPreparation} from './read-local-preparation.mjs';
const read=n=>fs.readFileSync(new URL(n,import.meta.url));
const dag=fs.readFileSync('docs/product/DomainHarness_v0.11.10_TASK_DAG.json'),reg=read('./local-scope-register.json'),receipt=read('../dm3-er01-transition.json');
const s=JSON.parse(reg).scopes.find(s=>s.contract.purpose==='TEACHER');
const q={scopeId:s.scopeId,contractDigest:s.contractDigest,stage:'LOCAL_DATA_OR_IMPLEMENTATION_PREPARATION',externalCall:false,studentRelease:false,production:false,heldoutAccess:false,blockedOperation:false,deniedOperationOverlap:false};
assert.equal(readLocalPreparation(dag,reg,receipt,q).status,'LOCAL_PREPARATION_CONTRACT_VALID');
// Synthetic native templates: explicit preview vs explicit deferral, paired facts.
// These are candidate authoring assets, not independently verified student data.
const templates={
 en:[
 ['Show me the estimated total for this confirmed order.','Keep the confirmed order as it is; leave the estimate for later.'],
 ['Please calculate a preview of the current confirmed total.','Please leave the current confirmed total unpreviewed.'],
 ['I would like a price estimate for the order we confirmed.','I would rather not see an estimate for the order we confirmed.'],
 ['Display the tentative total for the confirmed items.','Hold off on displaying the tentative total for the confirmed items.']
 ],
 zh:[
 ['请显示已确认订单的预计金额。','先保留已确认订单，暂时不看预计金额。'],
 ['帮我查看当前确认商品的费用预估。','当前确认商品的费用预估先不用显示。'],
 ['我想看看这笔确认订单的报价预估。','这笔确认订单的报价预估我暂时不想看。'],
 ['请展示已确认商品的预计合计。','已确认商品的预计合计晚点再展示。']
 ]};
const rows=[];
for(const [language,pairs] of Object.entries(templates))for(const [i,pair] of pairs.entries())for(const quantity of [1,4,7])for(const [j,text] of pair.entries()){
 const family='local-teacher-'+language+'-'+i+'-q'+quantity;
 rows.push({caseId:family+'-'+j,family,language,input:{text,confirmedUpdatedQuantity:quantity,allowedActions:['preview','ask']},expected:j===0?{action:'preview',quantity}:{action:'ask',quantity:null},split:'TRAIN_CANDIDATE_ONLY',source:'NATIVE_TEMPLATE',independentSeal:null,studentRelease:false});
}
assert.equal(rows.length,48);
assert.equal(new Set(rows.map(r=>r.caseId)).size,48);
assert.equal(new Set(rows.map(r=>r.family)).size,24);
const dev=JSON.parse(read('./semantic-residual.json'));
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/\s+/g,' ').trim();
const prior=new Set(dev.cases.map(r=>norm(r.input.text)));
assert.equal(rows.filter(r=>prior.has(norm(r.input.text))).length,0);
assert(rows.every(r=>r.expected.action==='ask'?r.expected.quantity===null:r.expected.quantity===r.input.confirmedUpdatedQuantity));
console.log(JSON.stringify({schema:'dh-r57-er02-native-teacher-candidates/v1',status:'LOCAL_TRAIN_CANDIDATE_PREPARATION_ONLY',scopeId:s.scopeId,contractDigest:s.contractDigest,rows,counts:{rows:48,families:24,uniqueTexts:new Set(rows.map(r=>norm(r.input.text))).size,exactTextOverlapWithPrior30Dev:0,structuralFactConsistency:48},limits:['Native templates only; same text reused across quantities, not 24 independent language families.','No independent semantic seal, no claim of generalization, no student release or training.','Exact-text overlap check only against the prior visible 30-case development diagnostic; no heldout access.'],dispatch:false,qualification:false,studentRelease:false,newModelCalls:0},null,2));
