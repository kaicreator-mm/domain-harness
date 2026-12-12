import fs from 'node:fs';import assert from 'node:assert/strict';
import {inspect,digest} from './pipeline.mjs';
const read=(d,n)=>JSON.parse(fs.readFileSync(new URL('../'+d+'/'+n,import.meta.url)));
const prior=read('r55-domain-pipeline','portfolio-lineage-risk.json'),out=[];
for(const d of prior.domains){
 const dir='r55-'+d.domain,rows=['pilot-01-','pilot-02-','pilot-03-'].flatMap(p=>read(dir,p+'inputs.json')),fm=new Map();
 for(const r of rows){if(!fm.has(r.family))fm.set(r.family,[]);fm.get(r.family).push(r)}
 const decisions=[],hold=new Set();
 for(const group of d.exactPairs){
  const partitions=new Map();
  for(const r of group){const k=[r.split,r.language,r.stratum].join('/');if(!partitions.has(k))partitions.set(k,[]);partitions.get(k).push(r)}
  for(const g of partitions.values()){
   const [keep,...redundant]=g.slice().sort((a,b)=>a.family.localeCompare(b.family));
   for(const r of redundant){const pair=fm.get(r.family);assert.equal(pair.length,2);pair.forEach(x=>hold.add(x.id));decisions.push({family:r.family,retainedComparator:keep.family,disposition:'HOLD_SAME_LANGUAGE_EXACT_PAIR_REDUNDANCY',reason:'Same split, language, declared goal and exact request/host-world pair; do not count as distinct scenario.'})}
  }
  if(new Set(group.map(x=>x.language)).size>1)decisions.push({families:group.map(x=>x.family),disposition:'BILINGUAL_CONTRAST_NOT_INDEPENDENT_MECHANISM'});
 }
 for(const ids of d.crossSplitRequests)decisions.push({caseIds:ids,disposition:'REQUEST_COLLISION_REVIEW_REQUIRED',reason:'Single request may be a legitimate changed-world or changed-intent contrast; no automatic release or quarantine.'});
 const candidateIds=rows.filter(r=>!hold.has(r.id)).map(r=>r.id);
 assert.equal(candidateIds.length+hold.size,450);
 out.push({domain:d.domain,rawCases:450,heldCases:[...hold],candidateCases:candidateIds.length,decisions,sharedQuestionGroups:d.crossSplitQuestions.length,semanticStatus:'NOT_SEALED',dispatch:false});
}
const report={schema:'dh-r55-portfolio-exact-pair-disposition/v1',status:'IMPLEMENTER_REDUNDANCY_HOLD_NOT_SEALED',domains:out,heldCases:out.reduce((n,r)=>n+r.heldCases.length,0),sameLanguageRedundantPairs:out.reduce((n,r)=>n+r.decisions.filter(x=>x.disposition==='HOLD_SAME_LANGUAGE_EXACT_PAIR_REDUNDANCY').length,0),bilingualContrastGroups:out.reduce((n,r)=>n+r.decisions.filter(x=>x.disposition==='BILINGUAL_CONTRAST_NOT_INDEPENDENT_MECHANISM').length,0),dispatch:false,fit:false,heldout:'NOT_READ'};
console.log(JSON.stringify(report,null,2));
