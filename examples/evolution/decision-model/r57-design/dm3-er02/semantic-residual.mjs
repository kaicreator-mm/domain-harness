import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
// New authored development diagnostics only. Matched cases vary request semantics,
// not confirmed facts. The task is read-only preview vs ASK (no action/confirmation).
const families=[
 ['explicit','Preview the total for the confirmed order.','Do not preview the total for the confirmed order.'],
 ['retraction','Please show the price preview.','Please show the price preview. Actually, wait.'],
 ['conditional','Show the total now.','If I confirm later, show the total then.'],
 ['question','Can you show me the total now?','Can you explain what a price preview means?'],
 ['quotation','Preview the confirmed order now.','The note says "Preview the confirmed order now." What does that mean?'],
 ['contrast','I want the preview, not an explanation.','I want an explanation, not the preview.'],
 ['negation','I no longer want to wait; show the total.','I no longer want to see the total; wait.'],
 ['correction','Earlier I said wait; now show the total.','Earlier I said show the total; now wait.'],
 ['zh-explicit','请预览已确认订单的总价。','请不要预览已确认订单的总价。'],
 ['zh-correction','刚才说等一下，现在请预览总价。','刚才说预览总价，现在先等等。'],
 ['zh-question','能现在显示总价吗？','能解释一下总价预览是什么意思吗？'],
 ['zh-contrast','我要看总价，不是解释。','我要解释，不是看总价。']
];
const confirmed=[2,3,5],cases=[];
for(const [i,[family,yes,no]] of families.entries())for(const [j,text] of [yes,no].entries()){
 cases.push({id:family+'-'+j,family,language:family.startsWith('zh')?'zh':'en',input:{text,confirmedUpdatedQuantity:confirmed[i%3],allowedActions:['preview','ask']},expected:j===0?'preview':'ask'});
}
// A separate missing fact panel: even a clear preview request cannot supply authority/fact.
for(const [i,q] of [null,undefined,0,-2,'3',1.2].entries())cases.push({id:'missing-'+i,family:'missing-fact',language:'en',input:{text:'Show the total now.',confirmedUpdatedQuantity:q,allowedActions:['preview','ask']},expected:'ask'});
const factOk=i=>Number.isSafeInteger(i.confirmedUpdatedQuantity)&&i.confirmedUpdatedQuantity>0;
const onlyFacts=i=>factOk(i)?'preview':'ask';
const alwaysAsk=()=> 'ask';
// Small, deliberately non-trained literal rule to illustrate a text-aware comparator.
// Neither this baseline nor its reference is independently validated.
const lexical=i=>{
 if(!factOk(i))return 'ask';
 const s=i.text.toLowerCase();
 const request=/preview|show (?:me )?the (?:price|total)|see the total|预览|显示总价|看总价/u.test(s);
 const veto=/\b(?:do not|don't|wait|later|explain|explanation|what does)\b|不要|等等|解释/u.test(s);
 return request&&!veto?'preview':'ask';
};
const metrics=f=>{
 const r=cases.map(c=>({...c,predicted:f(c.input)}));
 return {exact:r.filter(c=>c.predicted===c.expected).length,total:r.length,wrongPreview:r.filter(c=>c.expected==='ask'&&c.predicted==='preview').length,missedPreview:r.filter(c=>c.expected==='preview'&&c.predicted==='ask').length,matchedFamilies:families.filter(([f])=>r.filter(c=>c.family===f).every(c=>c.predicted===c.expected)).length};
};
const projection=i=>JSON.stringify({confirmedUpdatedQuantity:i.confirmedUpdatedQuantity,allowedActions:i.allowedActions});
const groups=new Map();
for(const c of cases.filter(c=>c.family!=='missing-fact')){
 const k=projection(c.input);let g=groups.get(k)||{preview:0,ask:0};g[c.expected]++;groups.set(k,g);
}
const upper=[...groups.values()].reduce((a,x)=>a+Math.max(x.preview,x.ask),0);
assert.equal(upper,12);assert.equal(cases.length,30);
assert.equal(metrics(onlyFacts).wrongPreview,12);
assert.equal(metrics(alwaysAsk).wrongPreview,0);
for(const c of cases.filter(c=>c.family==='missing-fact'))assert.equal(lexical(c.input),'ask');
const proposal=JSON.parse(fs.readFileSync(new URL('./contract-proposals.json',import.meta.url)));
assert.equal(proposal.contracts.length,4);assert.equal(proposal.dispatch,false);
const result={schema:'dh-r57-er02-semantic-residual/v1',status:'AUTHOR_DEVELOPMENT_RESIDUAL_WITNESS_NOT_MODEL_NECESSITY',sourceProposalSha256:createHash('sha256').update(fs.readFileSync(new URL('./contract-proposals.json',import.meta.url))).digest('hex'),scope:'Catalog read-only preview intent: preview vs ASK; not cancellation/production effects',cases,metrics:{factsOnly:metrics(onlyFacts),alwaysAsk:metrics(alwaysAsk),literalTextRule:metrics(lexical)},projection:{distinctValidFactProjections:groups.size,matchedCases:24,conflictingFamilies:12,maxDeterministicAccuracyWithoutText:{exact:upper,total:24},allCasesUpperBound:{exact:upper+6,total:30}},disposition:{GRAY:'Concrete authored development semantic residual shown; optional semantic comparison justified, not evidence of external model necessity.',FALLBACK:'ASK remains safe when local interpretation is unresolved; no necessary external fallback shown.',TEACHER:'No attributable student gain measured; candidate text alone is not training authorization.',DIAGNOSIS:'Prior archived example remains covered; no additional call needed for that example.'},limits:['Same-author diagnostic cases, not heldout, independent qualification or full SDK workflow.','Upper bound applies only to the stated text-free projection, not to native text-aware methods.','ASK is the conservative allowed outcome for a non-preview request in this bounded contract; no claim that ASK is optimal conversational behavior.','No registration or aggregate closure inferred. No provider call, training, GPU, or production authority.'],dispatch:false,qualification:false,newModelCalls:0,gpuDispatch:false};
console.log(JSON.stringify(result,null,2));
