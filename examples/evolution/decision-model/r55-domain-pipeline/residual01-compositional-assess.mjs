import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {digest} from '../r52-dm2-compact/compact.mjs';import {aggregate} from '../r55-catalog/evidence-polarity.mjs';import {predictVisible} from './residual01-compositional-baseline.mjs';
const raw=n=>fs.readFileSync(new URL(n,import.meta.url)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex');
const panel=read('residual01-model-diagnostic-inputs.json'),all=read('residual01-visible-model-inputs.json'),ref=read('residual01-independent-reference.json');
assert.equal(sha(raw('residual01-independent-reference.json')),'f8dd3fe3df3b4584482cfb7beab636abbfdf5bc668672ad24ffa52845fee6966');
assert.equal(sha(raw('residual01-visible-model-inputs.json')),'2555a1672eab73bed1a45b232349f6eaeb88cd715672629e98cc7f7b1f24e5e5');
const byId=new Map(ref.rows.map(r=>[r.id,r])),labels=['SUPPORT','OPPOSE','IRRELEVANT','UNCERTAIN'];const cnt=(o,k,n=1)=>o[k]=(o[k]??0)+n;
const blank=()=>({expressions:0,claims:0,spans:0,spanMatched:0,vectorMatched:0,aggregateMatched:0,substantive:0,substantiveMatched:0,conflicts:0,conflictsRetained:0,confusion:{}});
function evaluate(rows,predict){const total=blank(),domains={},byGroup=new Map(),output=[];
for(const r of rows){const t=byId.get(r.id),x=r.modelInput;assert(t);assert.equal(t.taskDigest,digest(x.task));assert.deepEqual(t.spanIds,x.spans.map(s=>s.id));assert.deepEqual(t.claims.map(c=>c.key),x.claims.map(c=>c.claimKey??c.claimId));const got=predict(x);assert.equal(got.length,t.claims.length);let exact=true;const stats=[total,domains[x.domain]??=blank()];
for(const a of stats)a.expressions++;
for(const [i,c] of t.claims.entries()){const v=got[i];assert.equal(v.length,c.labels.length);assert(v.every(x=>labels.includes(x)));const ok=digest(v)===digest(c.labels),ag=aggregate(v);exact&&=ok;
for(const a of stats){a.claims++;a.spans+=v.length;a.vectorMatched+=Number(ok);a.aggregateMatched+=Number(ag===c.assessment);a.conflicts+=Number(c.assessment==='CONFLICT');a.conflictsRetained+=Number(c.assessment==='CONFLICT'&&ag==='CONFLICT');for(const [j,l] of c.labels.entries()){a.spanMatched+=Number(l===v[j]);a.substantive+=Number(l!=='IRRELEVANT');a.substantiveMatched+=Number(l!=='IRRELEVANT'&&l===v[j]);cnt(a.confusion,l+'->'+v[j]);}}
}
if(!byGroup.has(t.causalGroupId))byGroup.set(t.causalGroupId,[]);byGroup.get(t.causalGroupId).push(exact);output.push({id:r.id,taskDigest:r.taskDigest,vectors:got,allExact:exact});
}
assert([...byGroup.values()].every(x=>x.length===4));return{total,domains,groups:byGroup.size,wholeGroupsExact:[...byGroup.values()].filter(x=>x.every(Boolean)).length,rows:output};
}
const nullPredict=x=>x.claims.map(()=>x.spans.map(()=> 'IRRELEVANT'));
const fixed=evaluate(panel.rows,predictVisible),full=evaluate(all.rows,predictVisible),control=evaluate(panel.rows,nullPredict),fullControl=evaluate(all.rows,nullPredict);
assert.equal(fixed.total.spans,820);assert.equal(full.total.spans,4880);assert.equal(control.total.spanMatched,586);assert.equal(fullControl.total.spanMatched,3498);
const prior=read('residual01-successor-assessment.json');assert.equal(prior.total.spanMatched,421);
console.log(JSON.stringify({schema:'dh-r55-compositional-assessment/v1',status:'POSTHOC_VISIBLE_ONLY_BASELINE_DIAGNOSTIC_NOT_QUALIFIED',baselineSHA256:sha(raw('residual01-compositional-baseline.mjs')),fixed,full,control:{fixed:control.total,full:fullControl.total},gemmaFixed:prior.total,fitAuthorized:false,admitted:0,dev:'NOT_READ',heldout:'NOT_READ',limits:'Rule author inspected historical diagnostic outcomes and visible examples; posthoc research comparator, no independent generalization claim. No trained weights. Full panel risk-enriched. Rules do not execute native or authorize operations.'},null,2));
