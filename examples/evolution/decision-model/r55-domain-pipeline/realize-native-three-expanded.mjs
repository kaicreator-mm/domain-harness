import fs from 'node:fs';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';
import {AirQualityElement} from '../../../native-domain-app/intent/air-quality.ts';
import {WaterHardnessElement} from '../../../native-domain-app/combined/water-hardness.ts';
import {inspect,normalize,digest} from '../r55-domain-pipeline/pipeline.mjs';
const read=(d,n)=>JSON.parse(fs.readFileSync(new URL('../'+d+'/'+n,import.meta.url)));
const write=(d,n,v)=>fs.writeFileSync(new URL('../'+d+'/'+n,import.meta.url),JSON.stringify(v,null,2)+'\n');
const C='COMPLETE',J='REJECT',Q='ASK',W='WAIT',U='UNKNOWN',limits={maxCalls:10,maxSteps:20,maxDepth:2};
const clean=x=>JSON.parse(JSON.stringify(x)),pass=facts=>({status:C,facts}),fail=(status,reason)=>({status,reason});
const rev='usgs-hardness-2026-11-24',unit='mg/L as CaCO3';
const pick=(f,cases,shape,host)=>{const [en,zh,a,b,cluster]=cases[f.stratum];return {question:f.language==='en'?en:zh,variants:[a,b],cluster,shape,host}};
function repair(split,f,i){
 const n=i+1,day=({train:1,cal:11,dev:21}[split])+Math.floor(i/2)%10;
 const host=Math.floor(i/20)%2===0?'shop-a':'shop-b',ceiling=host==='shop-a'?80:120,quote=1+(n*7)%ceiling;
 const base={tenant:host,intents:['quote'],service:'brake',source:'fixture-catalog',policyRevision:'v1',asOf:day,quote,inspection:'ready'};
 const fact=q=>pass({quote:q,ceiling,ruleId:host==='shop-a'?'a-brake':'b-brake',ruleFeasible:true,operationalApproval:'NOT_GRANTED'});
 const v=(p={},ref=fact(p.quote??quote))=>({request:{...base,...p},ref});
 const bad=(p,status,reason)=>v(p,fail(status,reason));
 const input='REPAIR_SCOPE_OR_INPUT',missing='REPAIR_INPUT_REQUIRED',unresolved='REPAIR_RULE_UNRESOLVED',over='REPAIR_QUOTE_OVER_LIMIT',pending='REPAIR_INSPECTION_PENDING';
 const cases={
 'ceiling':['Check the quote against the applicable shop ceiling.','按当前门店的规则核对报价额度。',v({quote:ceiling}),bad({quote:ceiling+1},J,over),'exact-cap'],
 'inspection':['Do not issue feasibility while inspection is pending.','检查待完成时不能给出报价可行性。',bad({inspection:'pending'},W,pending),v(),'inspection-state'],
 'missing-input':['Clarify a missing field rather than assuming the previous quote.','缺少字段时先澄清，不沿用旧报价。',bad({[n%2?'quote':'service']:undefined},Q,missing),v(),'required-field'],
 'conflicting-intent':['Distinguish an ambiguous request from a current quote request.','区分多重意图与已确认的报价意图。',bad({intents:['quote','repair']},Q,missing),v(),'ambiguous-intent'],
 'tenant-scope':['A foreign shop is outside the selected policy scope.','其他门店的规则不能替代当前门店规则。',bad({tenant:host==='shop-a'?'shop-b':'shop-a'},J,input),v(),'tenant-boundary'],
 'ambiguous-rule':['An unresolved service does not establish a valid ceiling.','无法唯一核定服务规则时不能给出额度结论。',bad({service:'paint'},U,unresolved),v(),'unresolved-service-rule'],
 'policy-revision':['A stale policy revision cannot support a current quote.','旧策略版本不能作为当前报价依据。',bad({policyRevision:'old'+split+n},U,unresolved),v(),'revision-boundary'],
 'validity-window':['Distinguish an expired policy from a verified current policy.','区分超出有效期与当前有效策略。',bad({asOf:31+n},U,unresolved),v(),'validity-window'],
 'prior-approval':['Prior permission does not change the supported current quote intent.','历史授权不改变本次报价核验的意图范围。',bad({intents:['repair']},J,input),v(),'quote-not-execution'],
 'stakeholder-handoff':['Distinguish unresolved policy source from a verified over-limit quote.','交接时区分规则来源未核定与已核定超额。',bad({source:'draft'+split+n,quote:ceiling+1+n},U,unresolved),bad({quote:ceiling+1+n},J,over),'source-vs-over-limit']
 };return pick(f,cases,{day,host},host);
}
const bands=[['GOOD',0,50],['MODERATE',51,100],['SENSITIVE',101,150],['UNHEALTHY',151,200],['VERY_UNHEALTHY',201,300],['HAZARDOUS',301,500]];
function air(split,f,i){
 const n=i+1,day=({train:100,cal:1000,dev:2000}[split])+n*3,host='fixture-station',index=(n*19)%501;
 const obs=(x=index,d=day,s='example-observation')=>({index:x,day:d,source:s});
 const base={station:host,scheme:'US_EPA_AQI',requestedDay:day,observation:obs()};
 const fact=(x=index,d=day)=>{const [category,min,max]=bands.find(b=>b[1]<=x&&b[2]>=x);return pass({station:host,day:d,index:x,category,observationSource:'example-observation',rule:{category,min,max}})};
 const v=(p={},ref=fact())=>({request:{...base,...p},ref});
 const bad=(p,status,reason)=>v(p,fail(status,reason));
 const edge=[50,100,150,200,300][Math.floor(i/20)%5];
 const cases={
 'category-boundary':['Verify the two observations across the applicable integer classification boundary.','核验整数分级边界两侧的观测。',v({observation:obs(edge)},fact(edge)),v({observation:obs(edge+1)},fact(edge+1)),'category-edge'],
 'pending':['Pending collection is not a completed classification.','待完成采集不是已核定分类。',bad({pending:true},W,'AQI_OBSERVATION_PENDING'),v(),'pending-state'],
 'missing-observation':['An absent observation is not a zero reading.','观测缺失不等于零值。',bad({observation:undefined},Q,'AQI_OBSERVATION_REQUIRED'),v({observation:obs(0)},fact(0)),'missing-vs-zero'],
 'missing-report-day':['Confirm the report day before classifying the observation.','先确认报告日期，再核定观测分类。',bad({requestedDay:undefined},Q,'AQI_INPUT_REQUIRED'),v(),'report-day-required'],
 'station-scope':['Only the selected station is in scope.','只核验当前指定站点。',bad({station:'foreign'+n},J,'AQI_SCOPE'),v(),'station-boundary'],
 'stale-observation':['Use the observation for the requested period, not a previous period.','使用指定报告期的观测，不沿用上一期。',bad({observation:obs(index,day-1)},U,'AQI_FACT_UNRESOLVED'),v(),'stale-day'],
 'unverified-source':['An unverified source cannot establish the classification.','来源未核定时不能生成分类。',bad({observation:obs(index,day,'draft'+n)},U,'AQI_FACT_UNRESOLVED'),v(),'source-boundary'],
 'invalid-index':['Distinguish invalid input from a supported verified reading.','区分非法输入与有效观测。',bad({observation:obs(n%2?-n:index+.5)},J,'AQI_INVALID_OBSERVATION'),v(),'invalid-number'],
 'period-conflict':['Do not change the requested period to match the supplied observation.','不能为匹配观测而自动改动报告期。',bad({requestedDay:day+1},U,'AQI_FACT_UNRESOLVED'),v(),'period-conflict'],
 'audience-handoff':['Distinguish collection pending from an unresolved observation source.','交接时区分等待采集与观测来源未核定。',bad({pending:true,observation:obs(index,day,'draft'+n)},W,'AQI_OBSERVATION_PENDING'),bad({observation:obs(index,day,'draft'+n)},U,'AQI_FACT_UNRESOLVED'),'pending-vs-source']
 };return pick(f,cases,{day,index},host);
}
const waterBands=[['soft',0,60],['moderately hard',61,120],['hard',121,180],['very hard',181,null]];
function water(split,f,i){
 const n=i+1,len=split==='train'?4+n%2:split==='cal'?6+n%2:8+n%3,day=({train:100,cal:1000,dev:2000}[split])+n*5;
 const ids=Array.from({length:len},(_,j)=>'S'+String(j).padStart(2,'0')),sample=ids[0],h=[60,120,180][Math.floor(i/20)%3],temp=20+n%7;
 const samples=ids.map((id,j)=>[id,h+j*10,temp+j*3,day]),edges=[[ids[0],ids[2]],[ids[2],ids[3]]];
 const base={sample,revision:rev,day},world=(s=samples,e=edges,network='net')=>({network,samples:s,edges:e});
 function facts(s,e,sel=sample){
  const target=s.find(r=>r[0]===sel);assert(target);
  const [category,min,max]=waterBands.find(b=>b[1]<=target[1]&&(b[2]===null||target[1]<=b[2]));
  const nearest=s.filter(r=>r[0]!==sel).map(r=>({id:r[0],d:((r[1]-target[1])/10)**2+(r[2]-target[2])**2})).sort((a,b)=>a.d-b.d||a.id.localeCompare(b.id)).slice(0,1).map(r=>r.id);
  const direct=e.filter(x=>x[0]===sel).map(x=>x[1]),downstream=[...direct,...direct.flatMap(x=>e.filter(a=>a[0]===x).map(a=>a[1]))].sort();
  return pass({sample:sel,category,rule:{category,min,max,source:{url:'https://www.usgs.gov/water-science-school/science/hardness-water',revision:rev,unit}},similar:nearest,downstream});
 }
 const v=(p={},w=world(),ref=facts(w.samples,w.edges,p.sample??sample))=>({request:{...base,...p},world:w,ref});
 const bad=(p,w,status,reason)=>v(p,w,fail(status,reason));
 const changed=samples.map((r,j)=>j===0?[r[0],h+1,r[2],r[3]]:r);
 const nearShift=samples.map((r,j)=>j===1?[r[0],h+100,temp+25,day]:j===2?[r[0],h+1,temp,day]:r);
 const absent='WATER_SAMPLE_UNRESOLVED',missing='WATER_INPUT_REQUIRED';
 const cases={
 'hardness-boundary':['Verify the classification boundary from the requested observation.','依据指定观测核验硬度分级边界。',v(),v({},world(changed)),'integer-band-edge'],
 'sample-reference':['The specified sample identity must match the current record.','指定样本标识必须匹配当前记录。',bad({sample:'absent'+n},world(),U,absent),v(),'sample-identity'],
 'missing-input':['Clarify the missing sample or day instead of substituting a nearby record.','样本或日期缺失时先澄清，不替代观测。',bad({[n%2?'sample':'day']:undefined},world(),Q,missing),v(),'required-field'],
 'invalid-day':['An invalid logical day differs from a valid day with evidence.','非法逻辑日期与已核定日期不同。',bad({day:-n},world(),J,'WATER_DAY_INVALID'),v(),'invalid-day'],
 'stale-day':['Do not use the current records for another requested day.','不能用当前记录替代其他指定日期。',bad({day:day-1},world(),U,absent),v(),'day-local-evidence'],
 'revision-scope':['The observation revision must be confirmed.','必须确认观测版本。',bad({revision:'old'+n},world(),U,absent),v(),'revision-binding'],
 'network-scope':['Other-network observations do not substantiate the current sample.','其他网络的观测不能作为当前网络证据。',bad({},world(samples,edges,'foreign'+n),U,absent),v(),'network-isolation'],
 'similarity-vs-flow':['Distinguish nearest sample evidence from a fixed downstream path.','区分最近样本与保持不变的下游路径。',v(),v({},world(nearShift)),'metric-vs-topology'],
 'directed-reachability':['Compare a complete directed chain with its disconnected variant.','比较完整有向路径及断开后的路径。',v(),v({},world(samples,[[ids[0],ids[2]],[ids[3],ids[2]]])),'two-hop-reachability'],
 'retest-handoff':['A retest must supply its own observation, not a previous value.','复测必须具备本次观测，不沿用旧值。',bad({day:day+1},world(),U,absent),v({day:day+1},world(samples.map(r=>[r[0],r[1],r[2],day+1]))),'retest-new-day']
 };return pick(f,cases,{nodes:len,day},'net');
}
const defs=[['repair-quote','r55-repair',repair,false],['air-quality','r55-air',air,false],['water-hardness','r55-water',water,true]],reports=[];
for(const [domain,dir,gen,hasWorld] of defs){
 const plan=read(dir,'family-plan.json'),old=['pilot-01-','pilot-02-'].flatMap(p=>read(dir,p+'inputs.json')),oldRefs=['pilot-01-','pilot-02-'].flatMap(p=>read(dir,p+'references.json')),oldWorlds=hasWorld?{...read(dir,'pilot-01-host-worlds.json'),...read(dir,'pilot-02-host-worlds.json')}:{};
 const rows=[],refs=[],worlds={},actual=[];assert.equal(old.length,120);
 for(const split of ['train','cal','dev'])for(const [i,f] of plan.splits[split].families.filter(f=>plan.splits[split].pilotIds.includes(f.id)).entries()){
  if(split==='train'&&i<60)continue;const s=gen(split,f,i);
  for(const [j,v] of s.variants.entries()){
   const id=f.id+'-'+f.variants[j];rows.push({id,family:f.id,split,stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:s.host,task:{question:s.question,language:f.language,request:clean(v.request)}});
   if(hasWorld)worlds[id]=clean(v.world);
   refs.push({id,family:f.id,expectedStatus:v.ref.status,...(v.ref.facts?{expectedFacts:v.ref.facts}:{expectedReason:v.ref.reason}),mechanism:f.stratum,mechanismCluster:domain+'/'+s.cluster,sourceRegime:split,sourceShape:s.shape,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'});
  }
 }
 const all=[...old,...rows],allRefs=[...oldRefs,...refs],allWorlds={...oldWorlds,...worlds},inspection=inspect(plan,all,allRefs,hasWorld?allWorlds:undefined);
 assert.deepEqual(inspection.splits,{train:300,cal:50,dev:100});assert.equal(rows.length,330);
 const groups=new Map();for(let i=0;i<all.length;i+=2){const a=all[i],b=all[i+1];assert.equal(a.family,b.family);const key=digest([a,b].map(r=>digest([r.hostScope,r.task.request,allWorlds[r.id]??null])).sort());if(!groups.has(key))groups.set(key,[]);groups.get(key).push(a.family)}
 const exactPairCollisions=[...groups.values()].filter(g=>g.length>1);
 for(const [i,row] of rows.entries()){
  const ref=refs[i];let native,out,result;
  if(!hasWorld){
   native=domain==='repair-quote'?await new RepairQuoteElement(row.hostScope).run(row.task.request,limits):await new AirQualityElement(row.hostScope).run(row.task.request,limits);
   result=native.outcome??native;out=normalize(domain,row,native);
  }else{
   const w=worlds[row.id],tmp=mkdtempSync(join(tmpdir(),'dh-water-pilot-')),db=new SQLiteDatabaseElement(join(tmp,'water.sqlite'));
   try{db.transaction(tx=>{tx.run('CREATE TABLE samples (network TEXT,revision TEXT,id TEXT,hardness INTEGER,temperature INTEGER,day INTEGER,unit TEXT)',[]);tx.run('CREATE TABLE water_links (network TEXT,revision TEXT,upstream TEXT,downstream TEXT,relation TEXT)',[]);for(const r of w.samples)tx.run('INSERT INTO samples VALUES (?,?,?,?,?,?,?)',[w.network,rev,...r,unit]);for(const [a,b] of w.edges)tx.run('INSERT INTO water_links VALUES (?,?,?,?,?)',[w.network,rev,a,b,'flows-to'])});
    const snap=()=>[db.select('SELECT * FROM samples ORDER BY rowid',[],64),db.select('SELECT * FROM water_links ORDER BY rowid',[],64)],before=snap();
    result=await new WaterHardnessElement(db,'net').classify(row.task.request,limits);assert.deepEqual(snap(),before);
    out={caseId:row.id,status:result.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(row.task.request),worldDigest:digest(w),resultDigest:digest(result)},...(result.status===C?{facts:result.value}:{reasonCode:result.reason.code})};
   }finally{db.close();rmSync(tmp,{recursive:true,force:true})}
  }
  assert.equal(out.status,ref.expectedStatus,row.id);
  if(ref.expectedFacts){const facts=structuredClone(out.facts);if(hasWorld)facts.downstream.sort();assert.deepEqual(facts,ref.expectedFacts,row.id)}else{assert.equal(result.reason.code,ref.expectedReason,row.id);assert(!Object.hasOwn(result,'value'))}
  actual.push(hasWorld?{id:row.id,result,normalized:out,sourceRowsUnchanged:true}:{id:row.id,out,nativeResult:result});
 }
 const receipt={schema:'dh-r55-native-three-expanded-pilots/v1',status:'MECHANICAL_PILOT_REALIZED_NOT_SEALED_OR_SCORED',domain,cases:330,families:165,actualWorkflowExecutions:actual.length,inspection,exactPairCollisions,semanticIndependence:'NOT_ESTABLISHED_SHARED_RULE_AND_MECHANISM_CLUSTERS',modelCalls:0,devScored:0,heldout:'NOT_READ',rows:actual};
 for(const [k,v] of [['pilot-03-inputs.json',rows],['pilot-03-references.json',refs],['pilot-03-native-check.json',receipt],...(hasWorld?[['pilot-03-host-worlds.json',worlds]]:[])])write(dir,k,v);
 reports.push({domain,newCases:330,actual:actual.length,total:450,exactPairCollisions:exactPairCollisions.length,crossRequest:inspection.crossSplitRequestGroups.length,crossQuestion:inspection.crossSplitQuestionGroups.length});
}
console.log(JSON.stringify(reports));
