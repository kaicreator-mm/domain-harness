import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {digest} from './pipeline.mjs';
import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';
import {aggregate} from '../r55-catalog/evidence-polarity.mjs';
import {predict} from '../r55-catalog/polarity-template-baseline.mjs';
const [root,catRoot,multiRoot,out]=process.argv.slice(2),read=p=>JSON.parse(fs.readFileSync(p)),bytes=p=>fs.readFileSync(p),sha=b=>createHash('sha256').update(b).digest('hex');
const local=n=>new URL(n,import.meta.url),body=bytes(local('residual01-independent-review.md'));
assert.equal(sha(body),'0b6a360ecdb20e5d4c09ba75aec4a6cc0e4bccce4b8ecf7c1b0dcd83dd948f28');
const m=read(path.join(root,'manifest.json')),panel=read(path.join(root,'visible-review-panel.json')),lineage=read(path.join(root,'lineage-canonical-register.json'));
assert.equal(sha(bytes(path.join(root,'manifest.json'))),'e825f89d9c0f82b429baa6515f0a3528bf27f2e9d7332ddecad0f1ee3a094578');
for(const [n,v] of Object.entries(m.files)){const b=bytes(path.join(root,n));assert.equal(b.length,v.bytes);assert.equal(sha(b),v.sha256)}
assert.equal(m.sourceHead,'d3b71f486b1ec8c4e07dfdd03d9e722ecf50de1e');
const table=new Map();
for(const line of body.toString().split('\n')){
 if(!/^\|(?:cat|repair-quote|air-quality|education-learning)-g\d+\|/.test(line))continue;
 const [id,a,b,note]=line.slice(1,-1).split('|');assert(!table.has(id));
 const decode=s=>{const [vec,decision]=s.trim().split(/\s+/);assert(vec&&decision);return{vec:vec.split('/'),decision}};
 table.set('r55-residual01-'+id,{arms:[decode(a),decode(b)],note});
}
assert.equal(table.size,66);
const comp=new Map(lineage.components.flatMap(c=>c.groups.map(g=>[g,c.id]))),labels={S:'SUPPORT',O:'OPPOSE',I:'IRRELEVANT',U:'UNCERTAIN'},count=(o,k,n=1)=>o[k]=(o[k]??0)+n;
const author=new Map();
for(const [d,r] of [['catalog',catRoot],...['repair-quote','air-quality','education-learning'].map(d=>[d,path.join(multiRoot,d)])]){
 const base=d==='catalog'?catRoot:multiRoot;
 const rm=read(path.join(base,'manifest.json'));assert.equal(sha(bytes(path.join(base,'manifest.json'))),panel.sourceRoots[d==='catalog'?'catalog':'multidomain']);
 for(const [n,v] of Object.entries(rm.files)){const b=bytes(path.join(base,n));assert.equal(b.length,v.bytes);assert.equal(sha(b),v.sha256)}
 for(const w of ['wave-01','wave-02']){
  const a=read(path.join(r,w,'author-annotations.json'));
  for(const x of (d==='catalog'?a.annotations:a.items)){const id=x.visibleFamilyId??x.id;assert(!author.has(id));author.set(id,x)}
 }
}
const rows=[],seen=new Set(),summary={},labelCounts={},aggregateCounts={},decisions={},byComponent={},baseline={claims:0,spans:0,matchedSpans:0,matchedVectors:0,matchedAggregates:0,substantive:0,substantiveMatched:0,conflicts:0,conflictsRetained:0,confusion:{}},authorAgreement={claims:0,spans:0,matchedSpans:0,matchedVectors:0,matchedAggregates:0,confusion:{},byDomain:{},multiDecisions:{}};
const modelInputs=[];
for(const r of panel.rows){
 assert(!seen.has(r.id));seen.add(r.id);assert.equal(digest(r.task),r.taskDigest);assert.deepEqual(indexQuestion(r.task.question),r.spanIndex);
 const g=table.get(r.causalGroupId);assert(g);const arm=r.id.includes('-arm_0-')||r.id.includes('-arm-a-')?0:1;
 const v=g.arms[arm],spans=r.spanIndex.spans;assert.equal(v.vec.length,spans.length);assert(v.vec.every(s=>s.length===r.claims.length&&[...s].every(l=>labels[l])));
 const a=author.get(r.id);assert(a);assert.equal(a.taskDigest??a.canonicalVisibleTaskDigest,r.domain==='catalog'?r.taskDigest:lineage.canonicalMapping.find(x=>x.id===r.id).authorTaskDigest);
 const ac=new Map((a.atomicClaimPolarities??a.atomicClaims).map(x=>[x.claimKey??x.claimId,x]));
 const ds=summary[r.domain]??={expressions:0,claims:0,spans:0,labels:{},decisions:{}};ds.expressions++;
 const ref=[];
 const cstat=byComponent[comp.get(r.causalGroupId)]??={expressions:0,claims:0,spans:0};cstat.expressions++;
 for(const [i,c] of r.claims.entries()){
  const key=c.claimKey??c.claimId,expected=v.vec.map(s=>labels[s[i]]),assessment=aggregate(expected);
  const source=ac.get(key),av=source.spanVector??source.polarityVector;assert.equal(av.length,expected.length);
  ref.push({key,labels:expected,assessment});
  ds.claims++;cstat.claims++;ds.spans+=expected.length;cstat.spans+=expected.length;count(aggregateCounts,assessment);
  const da=authorAgreement.byDomain[r.domain]??={claims:0,spans:0,matchedSpans:0,matchedVectors:0,matchedAggregates:0};
  for(const t of [authorAgreement,da]){t.claims++;t.spans+=expected.length;t.matchedVectors+=Number(digest(av)===digest(expected));t.matchedAggregates+=Number(aggregate(av)===assessment)}
  expected.forEach((l,j)=>{count(labelCounts,l);count(ds.labels,l);count(authorAgreement.confusion,l+'->'+av[j]);for(const t of [authorAgreement,da])t.matchedSpans+=Number(l===av[j])});
  if(r.domain==='catalog'&&['NONE','MANDATORY','CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'].includes(c.claim.kind)){
   const got=predict(r.task.question,spans,c.claim);baseline.claims++;baseline.spans+=got.length;
   baseline.matchedVectors+=Number(digest(got)===digest(expected));baseline.matchedAggregates+=Number(aggregate(got)===assessment);
   if(assessment==='CONFLICT'){baseline.conflicts++;baseline.conflictsRetained+=Number(aggregate(got)==='CONFLICT')}
   expected.forEach((l,j)=>{baseline.matchedSpans+=Number(l===got[j]);count(baseline.confusion,l+'->'+got[j]);if(l!=='IRRELEVANT'){baseline.substantive++;baseline.substantiveMatched+=Number(l===got[j])}});
  }
 }
 const status=v.decision.split('/')[0];count(ds.decisions,status);count(decisions,r.domain+':'+status);
 if(r.domain!=='catalog')count(authorAgreement.multiDecisions,a.preCallDecision+'->'+status);
 rows.push({id:r.id,taskDigest:r.taskDigest,questionSHA256:r.spanIndex.questionSHA256,component:comp.get(r.causalGroupId),causalGroupId:r.causalGroupId,spanIds:spans.map(s=>s.id),claims:ref,decision:v.decision,fitEligible:false});
 // Separate visible-only payload. ID and lineage are external routing fields, never part of modelInput.
 modelInputs.push({id:r.id,taskDigest:r.taskDigest,modelInput:{domain:r.domain,task:r.task,spans:spans.map(s=>({id:s.id,text:s.text})),claims:r.claims}});
}
assert.equal(rows.length,264);assert.equal(new Set(rows.map(r=>r.causalGroupId)).size,66);
assert.deepEqual(labelCounts,{SUPPORT:458,OPPOSE:904,IRRELEVANT:3498,UNCERTAIN:20});
assert.deepEqual(aggregateCounts,{SUPPORTED:292,UNRESOLVED:730,CONFLICT:64,INSUFFICIENT:1014});
assert.equal(authorAgreement.claims,2100);assert.equal(authorAgreement.spans,4880);
fs.mkdirSync(out,{recursive:true});const write=(n,x)=>fs.writeFileSync(path.join(out,n),JSON.stringify(x,null,2)+'\n');
write('independent-reference.json',{schema:'dh-r55-residual01-consumed-independent-reference/v1',reviewComment:7543387948,reviewBodySHA256:sha(body),reviewedHead:'d417104bc93bcc58f9eeed0134760ce38486954b',sourcePanelSHA256:m.files['visible-review-panel.json'].sha256,rows,fitAuthorized:false,admitted:0});
write('visible-model-inputs.json',{schema:'dh-r55-residual01-visible-only-diagnostic-inputs/v1',rows:modelInputs,dispatchAuthorized:false});
const fileInfo=n=>({sha256:sha(bytes(path.join(out,n))),bytes:bytes(path.join(out,n)).length});
write('result.json',{schema:'dh-r55-residual01-independent-consumption/v1',status:'INDEPENDENT_REFERENCE_RECONSTRUCTED_SOURCE_BOUND_BASELINE_DIAGNOSTIC_COMPLETE',reviewComment:7543387948,reviewBodySHA256:sha(body),reference:fileInfo('independent-reference.json'),modelInputs:fileInfo('visible-model-inputs.json'),groups:66,expressions:264,claims:2100,spans:4880,labelCounts,aggregateCounts,summary,byComponent,baseline,authorAgreement,fitAuthorized:false,admitted:0,modelCalls:0,newNativeCalls:0,dev:'NOT_READ',heldout:'NOT_READ',limits:'Exact durable reviewer table reconstruction with independent counts; serialization differs from reviewer temporary receipt. Author comparison post-seal only. Risk-enriched source-only panel, not fit/evaluation split or proof of model benefit; frozen baseline only four supported claims. Visible pack is research-only; no dispatch or fit.'});
console.log(JSON.stringify(read(path.join(out,'result.json')),null,2));
