import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {scoreDecisions} from './score-decisions.mjs';

// Reusable descriptive assessment. The independent domain reference owner,
// not this report, owns qualification and actual business-effect evidence.
export function summarizeDomain(profile,inputs,references,predictions){
 const basic=scoreDecisions(inputs,references,predictions);
 const ids=profile.contracts.map(c=>c.id);
 assert.deepEqual(basic.map(r=>r.contract).sort(),[...ids].sort(),'PANEL_SCOPE');
 const refs=new Map(references.map(r=>[r.id,r])),preds=new Map(predictions.map(r=>[r.id,r]));
 const result={};
 const rate=(n,d)=>d?n/d:null;
 for(const contract of ids){
  const rs=inputs.filter(r=>r.input.decisionId===contract);
  assert.ok(rs.every(r=>profile.languages.includes(r.language)),'LANGUAGE_SCOPE');
  const contextPairs=new Map();
  for(const r of rs)if(refs.get(r.id).category==='context-pair'){
   if(!contextPairs.has(r.family))contextPairs.set(r.family,[]);
   contextPairs.get(r.family).push(r);
  }
  assert.ok([...contextPairs.values()].every(g=>g.length===2),'CONTEXT_PAIR_INCOMPLETE');
  const metric=(part,order)=>{
   if(!part.length)return null;
   const p=part.map(r=>{const v=preds.get(r.id);return order==='normal'?v:{...v,normal:v.reversed,reversed:v.normal}});
   return scoreDecisions(part,part.map(r=>refs.get(r.id)),p)[0];
  };
  const base=basic.find(r=>r.contract===contract);
  const orders={};
  for(const order of ['normal','reversed']){
   const pairsCorrect=[...contextPairs.values()].filter(g=>g.every(r=>preds.get(r.id)[order]===refs.get(r.id).target)).length;
   orders[order]={...metric(rs,order),languages:Object.fromEntries(profile.languages.map(l=>[l,metric(rs.filter(r=>r.language===l),order)])),contextPairs:contextPairs.size,contextPairsCorrect:pairsCorrect,contextPairRate:rate(pairsCorrect,contextPairs.size)};
  }
  result[contract]={orderPairs:base.orderPairs,orderConsistent:base.orderConsistent,orderConsistency:base.orderConsistency,orders};
 }
 return {status:'DESCRIPTIVE_METRICS_ONLY',quality:'NOT_QUALIFIED',businessEffects:'NOT_EVALUATED',results:result};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [profile,inputs,refs,predictions,output]=process.argv.slice(2);
 assert.ok(profile&&inputs&&refs&&predictions&&output);
 const read=p=>JSON.parse(readFileSync(p,'utf8'));
 const result=summarizeDomain(read(profile),read(inputs),read(refs),read(predictions));
 writeFileSync(output,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
}
