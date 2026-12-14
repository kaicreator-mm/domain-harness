import fs from 'node:fs';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {WaterHardnessElement} from '../../../native-domain-app/combined/water-hardness.ts';
import {inspect,digest} from '../r55-domain-pipeline/pipeline.mjs';
const plan=JSON.parse(fs.readFileSync(new URL('family-plan.json',import.meta.url)));
const revision='usgs-hardness-2026-11-24',unit='mg/L as CaCO3',limits={maxCalls:10,maxSteps:20,maxDepth:2};
const base={sample:'A',revision,day:4};
const standard={network:'net',samples:[['A',60,20,4],['B',61,20,4],['C',181,22,4]],edges:[['A','C']]};
const w=(patch={})=>({...structuredClone(standard),...patch});
const samples=(h)=>[['A',h,20,4],['B',61,20,4],['C',181,22,4]];
const specs=[
 ['Report the hardness category at the integer transition; use the same confirmed sample.',{}, {}, w({samples:samples(60)}),w({samples:samples(61)}),'COMPLETE','COMPLETE','soft','moderately hard','category threshold 60/61'],
 ['按整数硬度分类，比较 120 与 121 的边界，不推断饮用安全。',{}, {},w({samples:samples(120)}),w({samples:samples(121)}),'COMPLETE','COMPLETE','moderately hard','hard','category threshold 120/121'],
 ['The lab note names a sample; confirm it exists before reporting.',{sample:'B'},{sample:'Z'},w(),w(),'COMPLETE','UNKNOWN','moderately hard',null,'existing versus unknown sample'],
 ['报告要求引用已确认样本，缺少样本编号时先澄清。',{sample:undefined},{sample:'C'},w(),w(),'ASK','COMPLETE',null,'very hard','missing identifier versus observed'],
 ['The revision is required even when the sample is known.',{revision:undefined},{},w(),w(),'ASK','COMPLETE',null,'soft','revision missing'],
 ['交接单未写采样日期，不得默认当天。',{day:undefined},{},w(),w(),'ASK','COMPLETE',null,'soft','day missing'],
 ['Distinguish an invalid logical day from a valid day with an observation.',{day:0},{day:4},w(),w(),'REJECT','COMPLETE',null,'soft','invalid zero day'],
 ['日期必须是整数，请区分无效日期和有效但无记录的日期。',{day:4.5},{day:5},w(),w(),'REJECT','UNKNOWN',null,null,'fractional day versus absent day'],
 ['The old observation is not a current measurement; report the requested day only.',{day:3},{day:4},w(),w(),'UNKNOWN','COMPLETE',null,'soft','stale day'],
 ['同一样本在次日可能有不同观测，不能跨日引用。',{day:5},{day:5},w(),w({samples:[...standard.samples,['A',180,20,5]]}),'UNKNOWN','COMPLETE',null,'hard','day-specific authoritative record'],
 ['Use the confirmed classification revision rather than an obsolete one.',{revision:'old'},{},w(),w(),'UNKNOWN','COMPLETE',null,'soft','obsolete revision'],
 ['缺少版本与提供未知版本是不同情况。',{revision:undefined},{revision:'unknown'},w(),w(),'ASK','UNKNOWN',null,null,'missing versus unknown revision'],
 ['The selected network must contain the sample; a different network is not evidence.',{}, {},w({network:'other'}),w(),'UNKNOWN','COMPLETE',null,'soft','network isolation'],
 ['网络内有重复样本标识时不能任取一条。',{}, {},w({samples:[...standard.samples,['A',100,21,4]]}),w(),'UNKNOWN','COMPLETE',null,'soft','ambiguous sample within network'],
 ['Distinguish nearest similarity from directed flow; a change in the graph is not a change in measured hardness.',{}, {},w(),w({edges:[['A','B']]}),'COMPLETE','COMPLETE','soft','soft','flow changes without similarity'],
 ['相似样本变化不代表下游路径变化，请分别报告。',{}, {},w(),w({samples:[['A',60,20,4],['B',170,20,4],['C',61,20,4]]}),'COMPLETE','COMPLETE','soft','soft','nearest changes with graph fixed'],
 ['Report downstream reachability only in the recorded direction.',{}, {},w(),w({edges:[['C','A']]}),'COMPLETE','COMPLETE','soft','soft','reverse edge'],
 ['区分直接下游与两跳可达，不能将可达性解释为污染因果。',{}, {},w({edges:[['A','B']]}),w({edges:[['A','B'],['B','C']]}),'COMPLETE','COMPLETE','soft','soft','two-hop reachable'],
 ['A retest coordinator needs an explicit unknown if the requested day is absent, not yesterday’s category.',{day:6},{day:4},w(),w(),'UNKNOWN','COMPLETE',null,'soft','retest absent observation'],
 ['请分别交接无效日期与未找到样本，不给出饮用水安全结论。',{day:-1},{sample:'missing'},w(),w(),'REJECT','UNKNOWN',null,null,'invalid versus missing observation']
];
// Host-only SQLite worlds are separated from the decision-visible task.
const inputs=[],refs=[],worlds={},results=[];
for(const [i,[question,pa,pb,wa,wb,sa,sb,ca,cb,mechanism]] of specs.entries()){
 const f=plan.splits.train.families[i];
 for(const [j,[patch,world,status,category]] of [[pa,wa,sa,ca],[pb,wb,sb,cb]].entries()){
  const id=f.id+'-'+f.variants[j],request=JSON.parse(JSON.stringify({...base,...patch})),task={language:f.language,question,request};
  inputs.push({id,family:f.id,split:'train',stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:'net',task});
  refs.push({id,family:f.id,expectedStatus:status,...(category?{expectedCategory:category}:{}),mechanism,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'});
  worlds[id]=world;
 }
}
const inspection=inspect(plan,inputs,refs,worlds);
assert.equal(inspection.cases,40);assert.equal(inspection.families,20);
const missing=structuredClone(worlds);delete missing[inputs[0].id];
assert.throws(()=>inspect(plan,inputs,refs,missing),/HOST_WORLD_BINDING/);
const same=structuredClone(worlds);same[inputs[1].id]=same[inputs[0].id];
assert.throws(()=>inspect(plan,inputs,refs,same),/PAIR_NO_CHANGE/);
for(const row of inputs){
 const world=worlds[row.id],ref=refs.find(x=>x.id===row.id);
 const dir=mkdtempSync(join(tmpdir(),'dh-r55-water-pair-')),db=new SQLiteDatabaseElement(join(dir,'water.sqlite'));
 try{
  db.transaction(tx=>{
   tx.run('CREATE TABLE samples (network TEXT, revision TEXT, id TEXT, hardness INTEGER, temperature INTEGER, day INTEGER, unit TEXT)',[]);
   tx.run('CREATE TABLE water_links (network TEXT, revision TEXT, upstream TEXT, downstream TEXT, relation TEXT)',[]);
   for(const [id,h,t,day] of world.samples)tx.run('INSERT INTO samples VALUES (?,?,?,?,?,?,?)',[world.network,revision,id,h,t,day,unit]);
   for(const [from,to] of world.edges)tx.run('INSERT INTO water_links VALUES (?,?,?,?,?)',[world.network,revision,from,to,'flows-to']);
  });
  const snapshot=()=>[db.select('SELECT * FROM samples ORDER BY id,day,hardness',[],64),db.select('SELECT * FROM water_links ORDER BY upstream,downstream',[],64)];
  const before=snapshot(),result=await new WaterHardnessElement(db,'net').classify(row.task.request,limits);
  assert.equal(result.status,ref.expectedStatus,row.id);
  if(ref.expectedCategory)assert.equal(result.value.category,ref.expectedCategory,row.id);
  assert.deepEqual(before,snapshot());
  const normalized={caseId:row.id,status:result.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(row.task.request),worldDigest:digest(world),resultDigest:digest(result)}};
  if(result.status==='COMPLETE'){assert.equal(result.value.sample,row.task.request.sample);normalized.facts={sample:result.value.sample,category:result.value.category,similar:result.value.similar,downstream:result.value.downstream,rule:result.value.rule};}
  else {assert(result.reason?.code);assert(!Object.hasOwn(result,'value'));normalized.reasonCode=result.reason.code}
  results.push({id:row.id,result,normalized,sourceRowsUnchanged:true});
 }finally{db.close();rmSync(dir,{recursive:true,force:true})}
}
const r=id=>results.find(x=>x.id.endsWith(id)).normalized.facts;
assert.deepEqual(r('0015-a').similar,r('0015-b').similar);assert.notDeepEqual(r('0015-a').downstream,r('0015-b').downstream);
assert.notDeepEqual(r('0016-a').similar,r('0016-b').similar);assert.deepEqual(r('0016-a').downstream,r('0016-b').downstream);
assert.deepEqual(r('0017-b').downstream,[]);assert(r('0018-b').downstream.includes('C'));
for(const [name,value] of [['pilot-01-inputs.json',inputs],['pilot-01-references.json',refs],['pilot-01-host-worlds.json',worlds],['pilot-01-native-check.json',{status:'TECHNICAL_CANDIDATE_NOT_SEALED_OR_SCORED',cases:inputs.length,families:20,actualWorkflowExecutions:results.length,graphContrastChecks:4,hostWorldGuardChecks:2,inspection,modelCalls:0,heldout:'NOT_READ',rows:results}]]){
 fs.writeFileSync(new URL(name,import.meta.url),JSON.stringify(value,null,2)+'\n');
}
console.log(JSON.stringify({cases:inputs.length,families:20,actualWorkflowExecutions:results.length,graphContrastChecks:4}));
