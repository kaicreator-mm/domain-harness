import fs from 'node:fs';import assert from 'node:assert/strict';
import {inspect,digest} from './pipeline.mjs';
const read=(d,n)=>JSON.parse(fs.readFileSync(new URL('../'+d+'/'+n,import.meta.url)));
const domains=[['repair',false],['air',false],['water',true],['workshop',true],['inventory',true],['order',true],['transport',true],['education',true],['support',true],['energy',true],['compliance',true]];
const summaries=[];
for(const [key,hasWorld] of domains){
 const dir='r55-'+key,batches=['pilot-01-','pilot-02-','pilot-03-'];
 const rows=batches.flatMap(p=>read(dir,p+'inputs.json')),refs=batches.flatMap(p=>read(dir,p+'references.json')),worlds=hasWorld?Object.assign({},...batches.map(p=>read(dir,p+'host-worlds.json'))):{};
 const plan=read(dir,'family-plan.json'),q=inspect(plan,rows,refs,hasWorld?worlds:undefined);
 assert.equal(q.cases,450);assert.equal(q.families,225);
 const fm=new Map();for(const r of rows){if(!fm.has(r.family))fm.set(r.family,[]);fm.get(r.family).push(r)}
 const groups=new Map(),questions=new Map();
 const add=(m,k,v)=>{if(!m.has(k))m.set(k,[]);m.get(k).push(v)};
 for(const [family,pair] of fm){
  assert.equal(pair.length,2);const row=pair[0],entry={family,split:row.split,stratum:row.stratum,language:row.language};
  const exact=digest(pair.map(r=>digest([r.hostScope,r.task.request,worlds[r.id]??null])).sort());
  add(groups,exact,entry);add(questions,row.task.question.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,''),entry);
 }
 const exactPairs=[...groups.values()].filter(g=>g.length>1),crossSplitQuestions=[...questions.values()].filter(g=>new Set(g.map(r=>r.split)).size>1);
 assert.equal(crossSplitQuestions.length,q.crossSplitQuestionGroups.length);
 summaries.push({domain:key,rawCases:q.cases,families:q.families,exactPairs,crossSplitRequests:q.crossSplitRequestGroups,crossSplitQuestions,disposition:'RISK_REGISTER_ONLY_NOT_ADJUDICATED',dispatch:false});
}
console.log(JSON.stringify({schema:'dh-r55-portfolio-lineage-risk/v1',status:'RISK_REGISTER_NOT_SEAL',domains:summaries,totals:{domains:summaries.length,cases:summaries.reduce((a,b)=>a+b.rawCases,0),exactPairGroups:summaries.reduce((a,b)=>a+b.exactPairs.length,0),crossRequestGroups:summaries.reduce((a,b)=>a+b.crossSplitRequests.length,0),crossQuestionGroups:summaries.reduce((a,b)=>a+b.crossSplitQuestions.length,0)},note:'Exact pair digest includes host scope, request and host-only world. A shared normalized template is not proof of leakage. No automatic quarantine, no model scoring or independent data.',heldout:'NOT_READ',dispatch:false},null,2));
