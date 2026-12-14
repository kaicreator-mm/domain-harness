import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {join} from 'node:path';import {digest} from './pipeline.mjs';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex');
const root=process.argv[2],intake=read(new URL('gemini-b001-actual-intake-receipt.json',import.meta.url)),screen=read(new URL('gemini-b001-lineage-screen.json',import.meta.url));
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),intake.delivery.manifestSHA256);
const defs=[['workshop-planning','workshop'],['commercial-order','order'],['transport-logistics','transport'],['energy-monitoring','energy']];
const reports=[];
const add=(m,k,v)=>{if(!m.has(k))m.set(k,[]);m.get(k).push(v)};
for(const [domain,key] of defs){
 const p=join(root,domain),i=intake.domains.find(x=>x.domain===domain),s=screen.domains.find(x=>x.domain===domain);
 const mb=fs.readFileSync(join(p,'manifest.json'));assert.equal(sha(mb),i.manifestSHA256);const m=JSON.parse(mb);
 for(const n of ['inputs.json','references.json','host-worlds.json','family-index.json']){const b=fs.readFileSync(join(p,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
 const rows=read(join(p,'inputs.json')),worlds=read(join(p,'host-worlds.json')),index=read(join(p,'family-index.json')),refs=new Map(read(join(p,'references.json')).map(x=>[x.id,x]));
 assert.deepEqual(rows.map(x=>x.id).sort(),i.candidateIds);
 const fm=new Map(),gm=new Map(),im=new Map(index.map(x=>[x.family,x])),prior=new Map(),priorGroups=new Map();
 for(const r of rows){assert.equal(r.split,'train');add(fm,r.family,r)}
 assert.equal(fm.size,250);assert.equal(im.size,250);
 const fp=(rs,w)=>digest(rs.map(r=>digest([r.hostScope,r.task.request,w[r.id]])).sort());
 const outcome=(rs,w)=>digest(rs.map(r=>({request:digest([r.hostScope,r.task.request,w[r.id]]),reference:Object.fromEntries(Object.entries(refs.get(r.id)).filter(([k])=>k.startsWith('expected')))})).sort((a,b)=>a.request.localeCompare(b.request)));
 for(const [f,rs] of fm){assert.equal(rs.length,2);assert.equal(im.get(f).language,rs[0].language);assert.equal(im.get(f).stratum,rs[0].stratum);add(gm,fp(rs,worlds),{family:f,language:rs[0].language,stratum:rs[0].stratum,changed:im.get(f).changedVariable,cluster:im.get(f).mechanismCluster,referenceFingerprint:outcome(rs,worlds)})}
 const old=(n)=>['pilot-01-','pilot-02-','pilot-03-'].map(b=>read(new URL('../r55-'+key+'/'+b+n,import.meta.url)));
 const oldRows=old('inputs.json').flat().filter(x=>x.split==='train'),ow=Object.assign({},...old('host-worlds.json'));
 for(const r of oldRows)add(prior,r.family,r);
 for(const [f,rs] of prior){assert.equal(rs.length,2);add(priorGroups,fp(rs,ow),{family:f,language:rs[0].language,stratum:rs[0].stratum})}
 const groups=[],hold=new Set(),crossReview=new Set();
 for(const [fingerprint,g] of gm){
  const old=priorGroups.get(fingerprint)??[];
  if(g.length===1&&!old.length)continue;
  const sameGoal=new Set(g.map(x=>digest([x.stratum,x.changed,x.cluster,x.referenceFingerprint]))).size===1;
  const partitions=new Map();for(const f of g)add(partitions,digest([f.language,f.stratum,f.changed,f.cluster,f.referenceFingerprint]),f);
  const decisions=[];
  for(const part of partitions.values()){
   const [keep,...rest]=part.slice().sort((a,b)=>a.family.localeCompare(b.family));
   for(const r of rest){hold.add(r.family);decisions.push({family:r.family,comparator:keep.family,disposition:'HOLD_EXACT_SAME_LANGUAGE_SAME_DECLARED_GOAL_AND_LABELS',reason:'Identical typed pair, same language, declared change/goal and expected labels. Redundant structured scenario; keep raw phrasing for possible later language robustness use.'})}
  }
  if(old.length){for(const f of g)crossReview.add(f.family);decisions.push({families:g.map(x=>x.family),prior:old,disposition:'PRIOR_TRAIN_EXACT_PAIR_REVIEW',reason:'Preserve prior candidates; possible phrasing or explicit no-approval contrast. No independent mechanism credit.'})}
  if(new Set(g.map(x=>x.language)).size>1)decisions.push({families:g.map(x=>x.family),disposition:sameGoal?'BILINGUAL_SAME_TYPED_PAIR_NOT_INDEPENDENT_MECHANISM':'BILINGUAL_GOAL_OR_REFERENCE_DIFFERENCE_REVIEW'});
  if(!sameGoal)decisions.push({families:g.map(x=>x.family),disposition:'DECLARED_GOAL_OR_REFERENCE_DIFFERENCE_REVIEW'});
  groups.push({fingerprint,members:g,prior:old,sameGoal,decisions});
 }
 const internal=groups.filter(x=>x.members.length>1);assert.equal(internal.length,s.risks.exactPair.withinExternal.groups);assert.equal(groups.filter(x=>x.prior.length).length,s.risks.exactPair.priorTrain.groups);
 const holdIds=[...hold].flatMap(f=>fm.get(f).map(r=>r.id)).sort();
 reports.push({domain,rawFamilies:250,rawCases:500,uniqueTypedPairs:gm.size,withinExactGroups:internal.length,bilingualGroups:internal.filter(x=>new Set(x.members.map(f=>f.language)).size>1).length,sameDeclaredGoalGroups:internal.filter(x=>x.sameGoal).length,sameLanguageHoldFamilies:hold.size,holdIds,priorTrainReviewFamilies:[...crossReview].sort(),groups,semanticSealed:false});
}
const summary={schema:'dh-r55-gemini-b001-exact-pair-disposition/v1',status:'IMPLEMENTER_STRUCTURED_REDUNDANCY_DISPOSITION_NOT_SEALED',domains:reports,withinExactGroups:reports.reduce((n,r)=>n+r.withinExactGroups,0),bilingualGroups:reports.reduce((n,r)=>n+r.bilingualGroups,0),heldRedundantFamilies:reports.reduce((n,r)=>n+r.sameLanguageHoldFamilies,0),heldRedundantCases:reports.reduce((n,r)=>n+r.holdIds.length,0),priorTrainReviewFamilies:reports.reduce((n,r)=>n+r.priorTrainReviewFamilies.length,0),structuredPairsInFourDomains:reports.reduce((n,r)=>n+r.uniqueTypedPairs,0),notes:'Hold is for structured redundancy, not a final independent natural-language semantic adjudication; retain bilingual contrasts and raw data, no admission. Exact pair prior-train overlaps not auto removed. Other six domains had no exact internal pair group in prior screen.',admitted:0,dispatch:false,heldout:'NOT_READ'};
assert.equal(summary.withinExactGroups,458);
fs.writeFileSync(new URL('gemini-b001-exact-pair-disposition.json',import.meta.url),JSON.stringify(summary,null,2)+'\n');
console.log(JSON.stringify({...summary,domains:reports.map(({groups,holdIds,priorTrainReviewFamilies,...r})=>({...r,heldCases:holdIds.length,priorTrainReviewFamilies:priorTrainReviewFamilies.length}))}));
