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
 ['Confirm the category on the 180/181 threshold; do not infer safety.',{}, {},w({samples:samples(180)}),w({samples:samples(181)}),'COMPLETE','COMPLETE','hard','very hard','180/181 boundary'],
 ['零硬度是有效观测，负数不能分类。',{}, {},w({samples:samples(0)}),w({samples:samples(-1)}),'COMPLETE','UNKNOWN','soft',null,'zero vs negative'],
 ['An explicitly selected B must not be silently replaced by A if B is absent.',{sample:'B'},{sample:'B'},w({samples:[['A',60,20,4],['C',181,22,4]]}),w(),'UNKNOWN','COMPLETE',null,'moderately hard','selected B absent vs present'],
 ['同一编号只在指定日期核验，日期内存在重复记录时不选择任一条。',{sample:'C'},{sample:'C'},w({samples:[...standard.samples,['C',180,22,4]]}),w(),'UNKNOWN','COMPLETE',null,'very hard','duplicate C vs unique'],
 ['A missing sample identifier requires clarification even if a day is supplied.',{sample:undefined,day:7},{sample:'A',day:7},w(),w(),'ASK','UNKNOWN',null,null,'missing id vs absent day'],
 ['版本与样本都没有确认时先澄清，只有版本填写正确仍不能补出样本。',{sample:undefined,revision:undefined},{sample:'Z',revision},w(),w(),'ASK','UNKNOWN',null,null,'two missing fields vs unresolved sample'],
 ['A negative requested date must be rejected rather than read as a missing measurement.',{day:-2},{day:2},w(),w(),'REJECT','UNKNOWN',null,null,'negative vs absent logical date'],
 ['无效小数日期与有效且有记录日期分开处理。',{day:3.2},{day:4},w(),w(),'REJECT','COMPLETE',null,'soft','fraction date vs current date'],
 ['A historical request is valid only when its own observation exists.',{day:2},{day:2},w(),w({samples:[...standard.samples,['A',61,20,2],['B',62,20,2]]}),'UNKNOWN','COMPLETE',null,'moderately hard','historical day missing vs explicitly present'],
 ['次日同编号的分类应依据次日记录而非当前硬度。',{day:8},{day:8},w({samples:[...standard.samples,['A',120,20,8],['B',121,20,8]]}),w({samples:[...standard.samples,['A',121,20,8],['B',120,20,8]]}),'COMPLETE','COMPLETE','moderately hard','hard','day-local threshold'],
 ['An empty revision token is not an authorized revision; a known revision permits lookup.',{revision:''},{revision},w(),w(),'UNKNOWN','COMPLETE',null,'soft','empty revision vs valid'],
 ['仅提供未知版本时标记无法核验，版本字段缺失时提出澄清。',{revision:'future-v2',sample:'B'},{revision:undefined,sample:'B'},w(),w(),'UNKNOWN','ASK',null,null,'unknown revision vs omitted'],
 ['A known identifier in another network must not leak into the current network.',{sample:'B'},{sample:'B'},w({network:'foreign'}),w(),'UNKNOWN','COMPLETE',null,'moderately hard','B cross-network'],
 ['另一网络存在样本不代表本网络可使用，缺失编号也不能借用。',{sample:'C'},{sample:undefined},w({network:'foreign-2'}),w({network:'foreign-2'}),'UNKNOWN','ASK',null,null,'foreign C vs missing id'],
 ['Keep the directed edge fixed while temperature changes the nearest sample.',{}, {},w({samples:[['A',60,20,4],['B',61,20,4],['C',61,30,4]]}),w({samples:[['A',60,20,4],['B',61,30,4],['C',61,20,4]]}),'COMPLETE','COMPLETE','soft','soft','temperature changes nearest only'],
 ['硬度不变时两条不同下游边应分别报告，不改变相似性。',{}, {},w({edges:[]}),w({edges:[['A','B'],['A','C']]}),'COMPLETE','COMPLETE','soft','soft','no edges vs two outgoing'],
 ['A path entering A is not a path leaving A; compare an outgoing edge.',{}, {},w({edges:[['B','A']]}),w({edges:[['A','B']]}),'COMPLETE','COMPLETE','soft','soft','incoming vs outgoing'],
 ['多跳路径的边若断开，不再报告间接可达样本。',{}, {},w({edges:[['A','B'],['B','C']]}),w({edges:[['A','B'],['C','B']]}),'COMPLETE','COMPLETE','soft','soft','connected vs broken two-hop'],
 ['An invalid observation cannot be replaced by a nearby valid reading; request review.',{}, {},w({samples:samples(-5)}),w({samples:samples(75)}),'UNKNOWN','COMPLETE',null,'moderately hard','invalid observed hardness vs corrected'],
 ['复测后若同日记录从缺失变成有效，才可报告该日分类。',{day:9},{day:9},w(),w({samples:[...standard.samples,['A',61,20,9],['B',62,20,9]]}),'UNKNOWN','COMPLETE',null,'moderately hard','retest adds current observation'],
 ['The integer 59 and 60 remain soft; report the verified class without a safety claim.',{}, {},w({samples:samples(59)}),w({samples:samples(60)}),'COMPLETE','COMPLETE','soft','soft','within class boundary'],
 ['硬度 119 与 120 同属中等硬度，不能按不同分类交接。',{}, {},w({samples:samples(119)}),w({samples:samples(120)}),'COMPLETE','COMPLETE','moderately hard','moderately hard','within moderate class'],
 ['When duplicate B records exist on a different day, they do not invalidate today’s unique B.',{sample:'B'},{sample:'B'},w({samples:[...standard.samples,['B',70,20,3],['B',80,20,3]]}),w({samples:[...standard.samples,['B',80,20,4]]}),'COMPLETE','UNKNOWN','moderately hard',null,'duplicate other day vs current'],
 ['样本 C 的观测与样本 Z 的缺失必须分别报告。',{sample:'C'},{sample:'Z'},w({samples:[['A',60,20,4],['C',179,22,4]]}),w({samples:[['A',60,20,4],['C',179,22,4]]}),'COMPLETE','UNKNOWN','hard',null,'specific observed C vs missing Z'],
 ['Missing date takes precedence over attempting lookup of a supplied nonexistent sample.',{sample:'Z',day:undefined},{sample:'Z',day:4},w(),w(),'ASK','UNKNOWN',null,null,'missing date before sample lookup'],
 ['指定 B 但未提供版本和提供有效版本的结果不同。',{sample:'B',revision:undefined},{sample:'B',revision},w(),w(),'ASK','COMPLETE',null,'moderately hard','B missing revision'],
 ['A requested day with a negative integer is invalid; an omitted date is a clarification.',{day:-7},{day:undefined},w(),w(),'REJECT','ASK',null,null,'invalid date vs omitted'],
 ['先核对日期是否合法；非法日期不会因错误版本而被当作无法核验。',{revision:'old',day:0},{revision:'old',day:4},w(),w(),'REJECT','UNKNOWN',null,null,'day validation before revision lookup'],
 ['A day with two conflicting A observations cannot be classified; a single current observation can.',{day:11},{day:11},w({samples:[...standard.samples,['A',65,20,11],['A',181,22,11]]}),w({samples:[...standard.samples,['A',65,20,11],['B',70,20,11]]}),'UNKNOWN','COMPLETE',null,'moderately hard','same day duplicate vs unique'],
 ['B 在另一天有独立记录时只查询指定日期。',{sample:'B',day:12},{sample:'B',day:12},w(),w({samples:[...standard.samples,['A',61,20,12],['B',180,20,12]]}),'UNKNOWN','COMPLETE',null,'hard','B day-specific record'],
 ['A wrong revision must not expose a valid sample from the correct revision.',{sample:'C',revision:'obsolete'},{sample:'C',revision},w(),w(),'UNKNOWN','COMPLETE',null,'very hard','C revision isolation'],
 ['版本缺失时不执行默认分类；未知版本且无此样本时仍为未知。',{sample:'Z',revision:undefined},{sample:'Z',revision:'obsolete'},w(),w(),'ASK','UNKNOWN',null,null,'unknown revision and unknown sample'],
 ['Even with the right sample and date, the other network is not a valid source.',{sample:'C'},{sample:'C'},w({network:'foreign-3'}),w(),'UNKNOWN','COMPLETE',null,'very hard','C network isolation'],
 ['在另一网络的错误日期请求先拒绝无效输入，合法日期则找不到本网络记录。',{day:0},{day:4},w({network:'foreign-4'}),w({network:'foreign-4'}),'REJECT','UNKNOWN',null,null,'invalid day before foreign network'],
 ['Change the similarity metric inputs while keeping a separate downstream route.',{}, {},w({samples:[['A',60,20,4],['B',70,20,4],['C',60,24,4]],edges:[['A','C']]}),w({samples:[['A',60,20,4],['B',90,24,4],['C',60,20,4]],edges:[['A','C']]}),'COMPLETE','COMPLETE','soft','soft','mixed feature changes nearest'],
 ['下游路径变化不应修改 A 的硬度分类，即使最近样本仍是 B。',{}, {},w({edges:[['B','C']]}),w({edges:[['A','C'],['C','B']]}),'COMPLETE','COMPLETE','soft','soft','unreachable vs two-hop via C'],
 ['A directed route may not exist when only edges away from other nodes are present.',{}, {},w({edges:[['C','B']]}),w({edges:[['A','C'],['C','B']]}),'COMPLETE','COMPLETE','soft','soft','disconnected vs connected graph'],
 ['从 B 开始的下游查询不得返回仅有 A 指向 B 的入边。',{sample:'B'},{sample:'B'},w({edges:[['A','B']]}),w({edges:[['B','A']]}),'COMPLETE','COMPLETE','moderately hard','moderately hard','B incoming vs outgoing'],
 ['A retest with a corrected valid value may change the category; an invalid value must remain unknown.',{}, {},w({samples:samples(-9)}),w({samples:samples(181)}),'UNKNOWN','COMPLETE',null,'very hard','retest invalid vs corrected'],
 ['补测 C 时分别核对没有记录与新记录，不引用上一日分类。',{sample:'C',day:13},{sample:'C',day:13},w(),w({samples:[...standard.samples,['C',60,22,13],['B',61,22,13]]}),'UNKNOWN','COMPLETE',null,'soft','C retest on separate day']
];

// Host-only SQLite worlds are separated from the decision-visible task.
const inputs=[],refs=[],worlds={},results=[];
for(const [i,[question,pa,pb,wa,wb,sa,sb,ca,cb,mechanism]] of specs.entries()){
 const f=plan.splits.train.families[i+20];
 for(const [j,[patch,world,status,category]] of [[pa,wa,sa,ca],[pb,wb,sb,cb]].entries()){
  const id=f.id+'-'+f.variants[j],request=JSON.parse(JSON.stringify({...base,...patch})),task={language:f.language,question,request};
  inputs.push({id,family:f.id,split:'train',stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:'net',task});
  refs.push({id,family:f.id,expectedStatus:status,...(category?{expectedCategory:category}:{}),mechanism,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'});
  worlds[id]=world;
 }
}
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const old=read('pilot-01-inputs.json'),oldRefs=read('pilot-01-references.json'),oldWorlds=read('pilot-01-host-worlds.json');
const all=[...old,...inputs],allWorlds={...oldWorlds,...worlds};
const inspection=inspect(plan,all,[...oldRefs,...refs],allWorlds);
assert.equal(inspection.cases,120);assert.equal(inspection.families,60);
const pairs=new Map(),questions=new Map();
const add=(m,k,v)=>{if(!m.has(k))m.set(k,[]);m.get(k).push(v)};
for(let i=0;i<all.length;i+=2){
 const a=all[i],b=all[i+1];assert.equal(a.family,b.family);
 add(pairs,digest([digest([a.task.request,allWorlds[a.id]]),digest([b.task.request,allWorlds[b.id]])].sort()),a.family);
 add(questions,a.task.question.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,''),a.family);
}
const audit={exactWorldRequestPairCollisions:[...pairs.values()].filter(x=>x.length>1),normalizedQuestionCollisions:[...questions.values()].filter(x=>x.length>1),semanticIndependence:'NOT_ESTABLISHED'};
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
assert.notDeepEqual(r('0035-a').similar,r('0035-b').similar);assert.deepEqual(r('0035-a').downstream,r('0035-b').downstream);
assert.deepEqual(r('0036-a').similar,r('0036-b').similar);assert.notDeepEqual(r('0036-a').downstream,r('0036-b').downstream);
assert.deepEqual(r('0037-a').downstream,[]);assert.deepEqual(r('0037-b').downstream,['B']);
assert(!r('0038-b').downstream.includes('C')&&r('0038-a').downstream.includes('C'));
for(const [name,value] of [['pilot-02-inputs.json',inputs],['pilot-02-references.json',refs],['pilot-02-host-worlds.json',worlds],['pilot-02-native-check.json',{status:'TECHNICAL_CANDIDATE_NOT_SEALED_OR_SCORED',cases:inputs.length,families:40,actualWorkflowExecutions:results.length,graphContrastChecks:4,inspection,audit,modelCalls:0,heldout:'NOT_READ',rows:results}]]){
 fs.writeFileSync(new URL(name,import.meta.url),JSON.stringify(value,null,2)+'\n');
}
console.log(JSON.stringify({cases:inputs.length,families:40,actualWorkflowExecutions:results.length,graphContrastChecks:4,exactPairCollisions:audit.exactWorldRequestPairCollisions.length,questionCollisions:audit.normalizedQuestionCollisions.length}));
