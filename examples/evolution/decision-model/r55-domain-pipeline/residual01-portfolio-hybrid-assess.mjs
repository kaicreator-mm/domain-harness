import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {digest} from '../r52-dm2-compact/compact.mjs';import {predictVisible} from './residual01-compositional-baseline.mjs';import {policies,applyPolicy,resolveClaim} from './residual01-hybrid-policy.mjs';
const raw=n=>fs.readFileSync(new URL(n,import.meta.url)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex');
const modelId=process.argv[2];assert(['minicpm5-15b-a2.5b','minicpm5-2b'].includes(modelId));const root='residual01-portfolio-results/'+modelId+'-actual-02/';const inputs=read('residual01-model-diagnostic-inputs.json'),ref=read('residual01-independent-reference.json'),prior=read(root+'assessment.json'),baseline=read('residual01-compositional-result.json');
assert.equal(sha(raw('residual01-independent-reference.json')),'f8dd3fe3df3b4584482cfb7beab636abbfdf5bc668672ad24ffa52845fee6966');
const sources=[[root+'portfolio-actual.jsonl',prior.journalSHA256]];
const model=new Map(),code={S:'SUPPORT',O:'OPPOSE',I:'IRRELEVANT',U:'UNCERTAIN'};
for(const [n,h] of sources){const b=raw(n);assert.equal(sha(b),h);const e=b.toString().trim().split('\n').map(JSON.parse),responses=new Map(e.filter(x=>x.kind==='RESPONSE').map(x=>[x.id,x]));for(const z of e.filter(x=>x.kind==='RESULT'&&x.status==='BOUND_UNVERIFIED')){assert(!model.has(z.id));assert.deepEqual(JSON.parse(responses.get(z.id).response.choices[0].message.content),z.vectors);model.set(z.id,z.vectors)}}
assert.equal(model.size,48);
const byId=new Map(ref.rows.map(x=>[x.id,x])),frozen=new Map(baseline.fixed.rows.map(x=>[x.id,x.vectors]));
const zero=()=>({spans:0,matched:0,answered:0,substantive:0,substantiveMatched:0,abstained:0,claims:0,exactVectors:0,aggregateMatched:0,claimAbstained:0,conflicts:0,conflictsRetained:0,falseSupport:0,missedOpposition:0,reversedOpposition:0,changedFromRule:0,repairedRuleErrors:0,introducedErrors:0});
const result={};for(const name of Object.keys(policies)){
 const total=zero(),domains={},groups=new Map();
 for(const row of inputs.rows){const x=row.modelInput,t=byId.get(row.id);assert.equal(t.taskDigest,digest(x.task));assert.deepEqual(t.spanIds,x.spans.map(s=>s.id));assert.deepEqual(t.claims.map(c=>c.key),x.claims.map(c=>c.claimKey??c.claimId));const rule=predictVisible(x);assert.deepEqual(rule,frozen.get(row.id));const v=model.get(row.id);const mv=v?x.claims.map((_,i)=>v.map(s=>code[s[i]])):null;
 const stats=[total,domains[x.domain]??=zero()];let exact=true;
 for(const [i,c] of t.claims.entries()){const pred=applyPolicy(name,rule[i],mv?.[i]),agg=resolveClaim(pred);exact&&=digest(pred)===digest(c.labels);
 for(const a of stats){a.claims++;a.exactVectors+=Number(digest(pred)===digest(c.labels));a.aggregateMatched+=Number(agg===c.assessment);a.claimAbstained+=Number(agg==='ABSTAIN');a.conflicts+=Number(c.assessment==='CONFLICT');a.conflictsRetained+=Number(c.assessment==='CONFLICT'&&agg==='CONFLICT');
 for(const [j,y] of c.labels.entries()){const z=pred[j],r=rule[i][j];a.spans++;a.matched+=Number(y===z);a.answered+=Number(z!==null);a.abstained+=Number(z===null);a.substantive+=Number(y!=='IRRELEVANT');a.substantiveMatched+=Number(y!=='IRRELEVANT'&&y===z);a.falseSupport+=Number(y==='IRRELEVANT'&&z==='SUPPORT');a.missedOpposition+=Number(y==='OPPOSE'&&z==='IRRELEVANT');a.reversedOpposition+=Number(y==='OPPOSE'&&z==='SUPPORT');a.changedFromRule+=Number(z!==r);a.repairedRuleErrors+=Number(r!==y&&z===y);a.introducedErrors+=Number(r===y&&z!==y);}
 }}
 if(!groups.has(t.causalGroupId))groups.set(t.causalGroupId,[]);groups.get(t.causalGroupId).push(exact);
 }
 assert.equal(total.spans,820);assert.equal(total.substantive,234);assert.equal(total.claims,360);assert.equal(groups.size,12);assert.equal(total.matched,685+total.repairedRuleErrors-total.introducedErrors);
 result[name]={total,domains,wholeGroupsExact:[...groups.values()].filter(g=>g.length===4&&g.every(Boolean)).length};
}
assert.equal(result.RULE_ONLY.total.matched,685);assert.equal(result.MODEL_ONLY.total.matched,prior.total.spanMatched);assert.equal(result.MODEL_ONLY.total.substantiveMatched,prior.total.substantiveMatched);assert.equal(result.MODEL_ONLY.total.answered,820);
console.log(JSON.stringify({schema:'dh-r55-residual01-hybrid-assessment/v1',status:'ACTUAL_CACHED_OUTPUT_COMPOSITION_DIAGNOSTIC_NOT_QUALIFIED',policySHA256:sha(raw('residual01-hybrid-policy.mjs')),sourceJournals:sources,groups:12,expressions:48,modelId,actualModelResponses:48,policies:result,fitAuthorized:false,admitted:0,newModelCalls:0,newNativeCalls:0,limits:'Posthoc comparison of six fixed policies using prior actual model output, not fresh inference or independent qualification. No policy winner chosen. I is a semantic label, not verified absence of obligation; abstention has explicit cost and remains in fixed denominator. Model missing falls back to rule except MODEL_ONLY. No runtime authorization.'},null,2));
