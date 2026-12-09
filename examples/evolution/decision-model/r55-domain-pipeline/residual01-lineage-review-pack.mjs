import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {digest} from './pipeline.mjs';
import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';
const [catRoot,multiRoot,out]=process.argv.slice(2);fs.mkdirSync(out,{recursive:true});
const read=p=>JSON.parse(fs.readFileSync(p)),sha=b=>createHash('sha256').update(b).digest('hex'),bytes=p=>fs.readFileSync(p);
const write=(n,o)=>fs.writeFileSync(path.join(out,n),JSON.stringify(o,null,2)+'\n');
const catReceipt=read(new URL('../r55-catalog/residual01-catalog-intake-result.json',import.meta.url)),multiReceipt=read(new URL('./residual01-multidomain-intake-result.json',import.meta.url));
const catRisk=new Set(catReceipt.risks.map(r=>r.id)),multiRisk=new Set(multiReceipt.risks.filter(r=>r.kind==='ASK_VS_REFUSE_OR_SCOPED_READONLY_REVIEW').map(r=>r.id));
const all=new Map(),rows=new Map(),parents=new Map(),typed=new Map(),branch=new Map(),selected=new Set();
function verified(root,expected){
 const m=read(path.join(root,'manifest.json'));assert.equal(sha(bytes(path.join(root,'manifest.json'))),expected);
 for(const [n,v] of Object.entries(m.files)){const b=bytes(path.join(root,n));assert.equal(b.length,v.bytes);assert.equal(sha(b),v.sha256)}
 return m;
}
verified(catRoot,catReceipt.rootManifestSHA256);verified(multiRoot,multiReceipt.rootManifestSHA256);
function append(g,f,claims,parent,reqKey,mechanism,reviewRisk){
 assert(!rows.has(f.id));rows.set(f.id,{id:f.id,domain:g.domain,causalGroupId:g.id,language:f.language,task:f.task,taskDigest:digest(f.task),spanIndex:indexQuestion(f.task.question),claims});
 if(!all.has(g.id))all.set(g.id,{...g,parent,mechanism,requestKey:reqKey,ids:[]});
 const a=all.get(g.id);assert.equal(a.requestKey,reqKey);a.ids.push(f.id);
 for(const [map,key] of [[parents,parent],[typed,reqKey],[branch,mechanism]]){
  if(!map.has(key))map.set(key,new Set());map.get(key).add(g.id);
 }
 if(reviewRisk)selected.add(g.id);
}
for(const w of ['wave-01','wave-02']){
 const v=read(path.join(catRoot,w,'visible-inputs.json')),a=read(path.join(catRoot,w,'author-annotations.json'));
 const am=new Map(a.annotations.map(x=>[x.visibleFamilyId,x]));
 for(const f of v.visibleFamilies){
  const x=am.get(f.visibleFamilyId);assert(x&&f.taskDigest===digest(f.task));
  append({id:f.causalGroupId,domain:'catalog'}, {...f,id:f.visibleFamilyId},x.atomicClaimPolarities.map(c=>({claimKey:c.claimKey,claim:c.claim})), 'catalog:'+f.category,'catalog:'+digest(f.task.requests),'catalog:'+f.generatorMechanismId,catRisk.has(f.visibleFamilyId)||x.candidateSemanticAnnotation.holdStatus!=='NONE');
 }
}
for(const d of ['repair-quote','air-quality','education-learning'])for(const w of ['wave-01','wave-02']){
 const dir=path.join(multiRoot,d,w),v=read(path.join(dir,'visible-inputs.json')),a=read(path.join(dir,'author-annotations.json'));
 const am=new Map(a.items.map(x=>[x.id,x]));
 for(const f of v.items){
  const x=am.get(f.id);assert(x&&x.canonicalVisibleTaskDigest===f.canonicalVisibleTaskDigest);
  const canonical=digest(f.task);
  append({id:f.causalGroupId,domain:d},f,Object.entries(a.atomicClaimDefinitions).map(([claimId,claimText])=>({claimId,claimText})), 'multi:'+f.mechanismId,'multi:'+digest([d,f.hostScope,f.task.request]),'multi:'+d+':'+f.mechanismId,multiRisk.has(f.id)||x.preCallDecision==='HOLD');
 }
}
// Select all known risk groups plus one actual group for each branch/parent per domain.
for(const s of branch.values())selected.add([...s].sort()[0]);
for(const s of typed.values())if(s.size>1)for(const id of s)selected.add(id);
const uf=new Map([...all.keys()].map(id=>[id,id]));
const find=x=>uf.get(x)===x?x:(uf.set(x,find(uf.get(x))),uf.get(x));
const union=(a,b)=>{const x=find(a),y=find(b);if(x!==y)uf.set(y,x)};
for(const s of [...parents.values(),...typed.values()]){const ids=[...s];for(const id of ids.slice(1))union(ids[0],id)}
const comps=new Map();
for(const g of all.values()){assert.equal(g.ids.length,4);const k=find(g.id);if(!comps.has(k))comps.set(k,[]);comps.get(k).push(g)}
const components=[...comps.values()].map((a,i)=>({id:'C'+String(i+1).padStart(2,'0'),groups:a.map(g=>g.id).sort(),parents:[...new Set(a.map(g=>g.parent))].sort(),domains:[...new Set(a.map(g=>g.domain))].sort(),visibleExpressions:a.length*4}));
const panel=[...selected].sort().flatMap(id=>all.get(id).ids.map(id=>rows.get(id)));
assert.equal(rows.size,768);assert.equal(all.size,192);
const counts={};for(const r of panel)counts[r.domain]=(counts[r.domain]??0)+1;
const coverage={};for(const g of all.values())if(selected.has(g.id))coverage[g.parent]=(coverage[g.parent]??0)+1;
const mapping=multiReceipt.groups.flatMap(g=>g.canonicalTaskDigests.map(x=>({id:x.id,group:g.id,authorTaskDigest:x.authorDigest,canonicalTaskDigest:x.digest,authorRequestDigest:g.authorRequestDigest,canonicalRequestDigest:g.canonicalRequestDigest,disposition:'RECOMPUTED_FROM_PINNED_SOURCE_NOT_AUTHOR_CORRECTION'})));
assert.equal(mapping.length,288);
write('visible-review-panel.json',{schema:'dh-r55-residual01-source-only-review-panel/v1',sourceRoots:{catalog:catReceipt.rootManifestSHA256,multidomain:multiReceipt.rootManifestSHA256},status:'SOURCE_ONLY_INDEPENDENT_ANNOTATION_REQUIRED',rows:panel});
write('lineage-canonical-register.json',{schema:'dh-r55-residual01-lineage-canonical-register/v1',status:'LOCAL_COMPONENTS_ONLY_NOT_FIT_SPLIT',sourceRoots:{catalog:catReceipt.rootManifestSHA256,multidomain:multiReceipt.rootManifestSHA256},groups:[...all.values()],components,canonicalMapping:mapping,reviewPanel:{selectedGroups:[...selected].sort(),counts,coverage},fitAuthorized:false,admitted:0,limits:'Connected components bind exact within-domain host/request equality and shared mechanism parents across domains. No train/cal/dev/heldout comparison or latent semantic isolation claim; no split assigned. Panel selected from risk groups and first per branch; not random, not representative score.'});
const files={};for(const n of ['visible-review-panel.json','lineage-canonical-register.json']){const b=bytes(path.join(out,n));files[n]={sha256:sha(b),bytes:b.length}}
write('manifest.json',{schema:'dh-r55-residual01-review-pack/v1',sourceHead:'d3b71f486b1ec8c4e07dfdd03d9e722ecf50de1e',files,groups:192,expressions:768,panelGroups:selected.size,panelExpressions:panel.length,panelClaims:panel.reduce((n,r)=>n+r.claims.length,0),panelSpans:panel.reduce((n,r)=>n+r.claims.length*r.spanIndex.spans.length,0),componentCounts:components.map(c=>({id:c.id,groups:c.groups.length,parents:c.parents,domains:c.domains})),counts,fitAuthorized:false,admitted:0});
console.log(JSON.stringify(read(path.join(out,'manifest.json')),null,2));
