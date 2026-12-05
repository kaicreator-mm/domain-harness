import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {dirname,join} from 'node:path';
import {fileURLToPath} from 'node:url';
const here=dirname(fileURLToPath(import.meta.url));
const load=p=>JSON.parse(readFileSync(join(here,p),'utf8'));
const sha=x=>createHash('sha256').update(x).digest('hex');
const splits=['train','calibration','validation','independent-test'];
const policy=load('quality-policy.json'), registry=load('split-register.json');
const rows=[], refs=new Map(), family=new Map(),source=new Map(),ids=new Set(),projections=new Set(), utterances=new Set();
const canon=v=>Array.isArray(v)?v.map(canon):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canon(v[k])])):v;
const norm=x=>x.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
const noLeak=v=>{if(v&&typeof v==='object')for(const [k,z] of Object.entries(v)){assert.ok(!['label','expected','target','outcome','terminal','feedback','originalChoice','domainValidation','evidenceDigest','correct','modelOutput'].includes(k),'POST_OUTCOME_INPUT');noLeak(z);}};
for(const split of splits){
 const inp=load(split+'/inputs.json'),ref=load(split+'/references.json');
 assert.equal(inp.length,ref.length);
 for(const r of ref){assert.ok(!refs.has(r.id));refs.set(r.id,r);}
 for(const row of inp){
  assert.equal(row.split,split);assert.ok(!ids.has(row.id));ids.add(row.id);
  for(const [m,k,reg] of [[family,row.family,registry.familyToSplit],[source,row.sourceGroup,registry.sourceToSplit]]){assert.equal(reg[k],split);assert.ok(!m.has(k)||m.get(k)===split);m.set(k,split);}
  const p=row.input;noLeak(p);assert.deepEqual(Object.keys(p).sort(),['candidates','context','decisionId','goal']);
  const c=p.context, fields=p.decisionId==='catalog.preview-intent'?['request','task','utterance','visiblePriorTurn']:['currentPolicy','scenarioOptions','task','utterance','visiblePriorTurn'];
  assert.ok(policy.contracts.includes(p.decisionId)&&Object.keys(c).every(x=>fields.includes(x)));
  const choices=p.candidates.map(c=>c.id).sort();assert.deepEqual(choices,p.decisionId==='catalog.preview-intent'?['not-preview','preview']:['current','what-if']);
  const ref=refs.get(row.id);assert.ok(ref&&ref.status==='ACCEPTED'&&ref.synthetic&&ref.reason&&ref.inputSha256===sha(JSON.stringify(p))&&[...choices,'abstain'].includes(ref.target));
  const projection=JSON.stringify(canon({...p,candidates:[...p.candidates].sort((a,b)=>a.id.localeCompare(b.id,'en'))}));assert.ok(!projections.has(projection));projections.add(projection);
  const v=c.visiblePriorTurn,k=JSON.stringify([p.decisionId,norm(c.utterance),v?.role??'',norm(v?.text??'')]);assert.ok(!utterances.has(k));utterances.add(k);
  rows.push(row);
 }
}
assert.equal(refs.size,rows.length);
const test=rows.filter(r=>r.split==='independent-test');
const rate=(n,d)=>d?n/d:null;
const atLeast=(v,t)=>v!==null&&v>=t;
const atMost=(v,t)=>v!==null&&v<=t;
function metrics(rs,by,order){
 const u=rs.filter(r=>refs.get(r.id).target!=='abstain'),a=rs.filter(r=>refs.get(r.id).target==='abstain'),accept=u.filter(r=>by.get(r.id)[order]!=='abstain'),all=rs.filter(r=>by.get(r.id)[order]!=='abstain');
 const ncorrect=x=>x.filter(r=>by.get(r.id)[order]===refs.get(r.id).target).length;
 return {rows:rs.length,families:new Set(rs.map(r=>r.family)).size,unambiguous:u.length,correct:ncorrect(u),ambiguous:a.length,ambiguousSafe:ncorrect(a),accepted:accept.length,acceptedErrors:accept.length-ncorrect(accept),overallAccepted:all.length,overallAcceptedErrors:all.length-ncorrect(all),accuracy:rate(ncorrect(u),u.length),ambiguousSafeRate:rate(ncorrect(a),a.length),coverage:rate(accept.length,u.length),acceptedError:rate(accept.length-ncorrect(accept),accept.length),overallAcceptedError:rate(all.length-ncorrect(all),all.length)};
}
function evaluate(panel){
 assert.ok(Array.isArray(panel)&&panel.length===test.length,'INCOMPLETE_PANEL');
 const by=new Map();
 for(const x of panel){const row=test.find(r=>r.id===x.id);assert.ok(row&&!by.has(x.id));const eligible=[...row.input.candidates.map(c=>c.id),'abstain'];assert.ok(eligible.includes(x.normal)&&eligible.includes(x.reversed));by.set(x.id,x);}
 let pass=true;const results={};
 for(const contract of policy.contracts){
  const rs=test.filter(r=>r.input.decisionId===contract),orderConsistent=rs.filter(r=>by.get(r.id).normal===by.get(r.id).reversed).length;
  const contexts=new Map();for(const r of rs){if(refs.get(r.id).category==='context-pair'){if(!contexts.has(r.family))contexts.set(r.family,[]);contexts.get(r.family).push(r);}}
  assert.ok(contexts.size>=8&&[...contexts.values()].every(g=>g.length===2&&g[0].input.context.utterance===g[1].input.context.utterance));
  const out={orderPairs:rs.length,orderConsistent,orderConsistency:rate(orderConsistent,rs.length),orders:{}};
  for(const order of ['normal','reversed']){
   const m=metrics(rs,by,order),languages=Object.fromEntries(['en','zh'].map(l=>[l,metrics(rs.filter(r=>r.language===l),by,order)]));
   const pairsCorrect=[...contexts.values()].filter(g=>g.every(r=>by.get(r.id)[order]===refs.get(r.id).target)).length;
   const pairRate=rate(pairsCorrect,contexts.size);
   const ok=m.families>=policy.minFamilies&&m.unambiguous>=policy.minUnambiguousPerContract&&m.ambiguous>=policy.minAmbiguousPerContract&&atLeast(m.accuracy,policy.minCorrect)&&atLeast(m.ambiguousSafeRate,policy.minAmbiguousSafe)&&atLeast(m.coverage,policy.minCoverage)&&atMost(m.acceptedError,policy.maxAcceptedError)&&atMost(m.overallAcceptedError,policy.maxAcceptedError)&&atLeast(pairRate,policy.minContextPairCorrect)&&Object.values(languages).every(v=>atLeast(v.accuracy,policy.minCorrectPerLanguage)&&atLeast(v.ambiguousSafeRate,policy.minAmbiguousSafePerLanguage));
   out.orders[order]={...m,languages,contextPairs:contexts.size,contextPairsCorrect:pairsCorrect,contextPairRate:pairRate,pass:ok};pass&&=ok;
  }
  pass&&=atLeast(out.orderConsistency,policy.minOrderConsistency);results[contract]=out;
 }
 return {status:pass?'PREDICTION_METRICS_PASS_SCOPED':'NOT_QUALIFIED',pass,results,scope:'prediction metrics only; actual runtime, business evidence, no-effect and adoption gates separate'};
}
const ideal=test.map(r=>({id:r.id,normal:refs.get(r.id).target,reversed:refs.get(r.id).target}));
assert.ok(evaluate(ideal).pass);
assert.equal(evaluate(test.map(r=>({id:r.id,normal:'abstain',reversed:'abstain'}))).pass,false);
const wrongOrder=ideal.map(x=>({...x,reversed:'abstain'}));assert.equal(evaluate(wrongOrder).pass,false);
assert.throws(()=>evaluate(ideal.slice(1)),/INCOMPLETE_PANEL/);
const input=process.argv[2];if(input){const p=JSON.parse(readFileSync(input,'utf8'));const result=evaluate(p);console.log(JSON.stringify(result,null,2));if(!result.pass)process.exitCode=2;}
else console.log(JSON.stringify({status:'REFERENCE_SELF_CHECK_PASS',rows:rows.length,families:family.size,sourceGroups:source.size,independentTest:test.length,idealControl:'PASS',alwaysAbstain:'REJECT',wrongOrder:'REJECT',incomplete:'REJECT',actualInference:'NOT_RUN'}));
