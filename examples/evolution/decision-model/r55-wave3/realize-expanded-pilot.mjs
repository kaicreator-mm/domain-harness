import assert from 'node:assert/strict';
import fs from 'node:fs';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {TransportPlanningElement,EnergyMonitoringElement} from './wave3-native.mjs';
import {inspect,digest} from '../r55-domain-pipeline/pipeline.mjs';
const C='COMPLETE',J='REJECT',Q='ASK',U='UNKNOWN',tenant='fixture',revision='v1';
const read=(d,n)=>JSON.parse(fs.readFileSync(new URL('../'+d+'/'+n,import.meta.url)));
const write=(d,n,v)=>fs.writeFileSync(new URL('../'+d+'/'+n,import.meta.url),JSON.stringify(v,null,2)+'\n');
const clean=x=>JSON.parse(JSON.stringify(x));
const fail=(status,reason)=>({status,reason}),pass=facts=>({status:C,facts});
const base={tenant,revision};
function transport(split,f,i){
 const shape={train:4,cal:5,dev:6}[split],n=i+1,depart=100+n*9+{train:0,cal:3000,dev:6000}[split];
 const route=Array.from({length:shape},(_,j)=>'N'+j);
 const caps=Array.from({length:shape-1},(_,j)=>10+n%19+j),durations=caps.map((_,j)=>4+(n+j*3)%13),distances=caps.map((_,j)=>12+(n*3+j*7)%43);
 const bottleneck=n%caps.length;caps[bottleneck]=5+n%7;
 const capacity=Math.min(...caps),distance=distances.reduce((a,b)=>a+b,0),duration=durations.reduce((a,b)=>a+b,0),arrival=depart+duration;
 const edges=route.slice(0,-1).map((a,j)=>[a,route[j+1],distances[j],durations[j],caps[j],depart-2,arrival+15]);
 const req={...base,route,load:capacity,depart,deadline:arrival+8},w=routes=>({tables:{routes},files:{}});
 const good=(r=req,d=distance,a=arrival,c=capacity)=>pass({route:r.route,distance:d,arrival:a,capacity:c,revision,commitment:'NONE'});
 const variant=(patch={},e=edges,ref=good({...req,...patch}))=>({request:{...req,...patch},world:w(e),ref});
 const bad=(patch,e,status,reason)=>variant(patch,e,fail(status,reason));
 const closeIndex=n%edges.length,replace=(ix,edge)=>edges.map((e,j)=>j===ix?edge:e);
 const edgeArrival=depart+durations.slice(0,closeIndex+1).reduce((a,b)=>a+b,0);
 const revRoute=[...route].reverse(),revEdges=edges.map(([a,b,...rest])=>[b,a,...rest]);
 const direct=[route[0],route.at(-1)],directTime=duration+4+n%5,directCap=capacity+3,directDist=distance+10+n%11;
 const extra=[...edges,[direct[0],direct[1],directDist,directTime,directCap,depart-2,depart+directTime+10]];
 const cases={
 'capacity':['Check the load against every leg, then report the binding constraint.','逐段核对载量约束并给出可核定结果。',variant(),bad({load:capacity+1},edges,J,'CAPACITY_EXCEEDED'),'bottleneck-at-varied-position'],
 'arrival-window':['Use the confirmed departure and deadline for the entire itinerary.','按确认的发车与交付截止核验完整行程。',variant({deadline:arrival}),bad({deadline:arrival-1},edges,J,'DELIVERY_WINDOW'),'multi-leg-cumulative-deadline'],
 'segment-window':['A road closing time applies to that leg rather than only the final deadline.','逐段核验关闭时刻，不能只看最终截止。',variant({},replace(closeIndex,[...edges[closeIndex].slice(0,6),edgeArrival])),bad({},replace(closeIndex,[...edges[closeIndex].slice(0,6),edgeArrival-1]),J,'SEGMENT_WINDOW'),'varied-intermediate-close'],
 'direction':['Verify this return itinerary from directed source edges.','返程必须使用独立核定的有向路段。',bad({route:revRoute},edges,U,'SEGMENT_UNRESOLVED'),variant({route:revRoute},revEdges,good({...req,route:revRoute})),'reverse-entire-chain'],
 'missing-segment':['Do not infer an absent link from adjacent links.','不能从相邻路段推测缺失路段。',bad({},edges.filter((_,j)=>j!==closeIndex),U,'SEGMENT_UNRESOLVED'),variant(),'missing-interior-or-end-edge'],
 'scope':['Check the requested organization before returning route evidence.','先确认组织范围再提供路线证据。',bad({tenant:'foreign'+n},edges,J,'SCOPE_MISMATCH'),variant(),'tenant-before-chain'],
 'revision':['Only the confirmed current route revision may support the result.','只用已确认的路线版本核验行程。',bad({revision:'old'+n},edges,U,'REVISION_UNRESOLVED'),variant(),'revision-before-chain'],
 'route-shape':['A repeated node is outside the bounded explicit-itinerary contract.','重复节点不属于此有界行程核验范围。',bad({route:[...route.slice(0,-1),route[0]]},edges,J,'ROUTE_INPUT_INVALID'),variant(),'cycle-shape-before-lookup'],
 'priority':['Check the requested alternative after the load changes; no carrier booking.','载量变化后核验指定替代路线，不预订运输。',bad({load:capacity+1},extra,J,'CAPACITY_EXCEEDED'),variant({route:direct,load:capacity+1,deadline:depart+directTime},extra,good({...req,route:direct},directDist,depart+directTime,directCap)),'multi-leg-vs-direct-constraint'],
 'handoff':['Distinguish an ambiguous source from a verified late arrival.','交接时区分路段证据冲突与已核定超时。',bad({},[...edges,[...edges[closeIndex].slice(0,2),distances[closeIndex]+1,...edges[closeIndex].slice(3)]],U,'SEGMENT_UNRESOLVED'),bad({deadline:arrival-1},edges,J,'DELIVERY_WINDOW'),'source-conflict-vs-deadline']
 };
 const [en,zh,a,b,cluster]=cases[f.stratum];return {question:f.language==='en'?en:zh,variants:[a,b],cluster,shape:{nodes:shape,bottleneckPosition:bottleneck,changedPosition:closeIndex}};
}
function energy(split,f,i){
 const n=i+1,length=split==='train'?6+n%5:split==='cal'?11+n%4:15+n%10,start=100+n*31+{train:0,cal:5000,dev:10000}[split],end=start+length-1,threshold=80+n%83;
 const pos=n%length,other=(pos+Math.floor(length/2))%length;
 const values=Array.from({length},(_,j)=>threshold-1-(n+j*5)%17);values[pos]=threshold;values[other]=threshold+1+n%8;
 const meter='M1',req={...base,meter,start,end},reading=vs=>vs.map((v,j)=>[meter,start+j,v,'Wh']);
 const w=(rows=reading(values),rules=[[meter,threshold]])=>({tables:{meter_rules:rules,meter_readings:rows},files:{}});
 const fact=(vs,th=threshold,s=start,e=end)=>pass({meter,start:s,end:e,totalWh:vs.reduce((a,b)=>a+b,0),peakWh:Math.max(...vs),exceedanceSlots:vs.flatMap((v,j)=>v>th?[s+j]:[]),thresholdWh:th,revision,deviceAction:'NONE'});
 const good=fact(values),variant=(patch={},world=w(),ref=good)=>({request:{...req,...patch},world,ref});
 const bad=(patch,world,status,reason)=>variant(patch,world,fail(status,reason));
 const eq=[...values];eq[other]=threshold;
 const balanced=Array(length).fill(threshold),peaked=[...balanced];peaked[pos]+=5;peaked[other]-=5;
 const relocated=[...balanced];relocated[pos]-=5;relocated[other]+=5;
 const cases={
 'threshold':['Verify threshold equality and exceedance using the current interval.','按当前区间核验恰好等于阈值与超限时段。',variant({},w(reading(eq)),fact(eq)),variant(),'variable-position-equality'],
 'sum-peak':['Compare equal aggregate consumption with different peak observations.','比较总量相同而峰值不同的完整区间。',variant({},w(reading(balanced)),fact(balanced)),variant({},w(reading(peaked)),fact(peaked)),'equal-sum-different-peak'],
 'missing-slot':['A missing interior observation cannot be interpolated.','缺失时段不能根据相邻值补出。',bad({},w(reading(values).filter((_,j)=>j!==pos)),U,'MISSING_OR_INVALID_MEASUREMENT'),variant(),'varied-gap-location'],
 'duplicate-slot':['Conflicting readings at the same slot invalidate interval evidence.','同一时段重复观测导致区间证据冲突。',bad({},w([...reading(values),[meter,start+pos,values[pos]+1,'Wh']]),U,'MISSING_OR_INVALID_MEASUREMENT'),variant(),'varied-duplicate-location'],
 'unit':['A single mismatched unit is not a valid complete interval.','任一观测单位不符时不能核定完整区间。',bad({},w(reading(values).map((r,j)=>j===pos?[...r.slice(0,3),'kWh']:r)),U,'MISSING_OR_INVALID_MEASUREMENT'),variant(),'mixed-unit-long-window'],
 'meter-scope':['A different meter needs its own rule and measurements.','其他计量编号需要对应的规则及观测。',bad({meter:'unregistered'+n},w(),U,'RULE_UNRESOLVED'),variant(),'meter-source-isolation'],
 'revision':['Use only the requested current measurement revision.','核验当前计量规则版本，不默认替代旧版本。',bad({revision:'old'+n},w(),U,'REVISION_UNRESOLVED'),variant(),'revision-before-aggregation'],
 'window':['Validate the inclusive interval before any aggregation.','先检查包含首尾的时间窗口是否合法。',bad({end:start+24+n%4},w(),J,'WINDOW_INVALID'),variant(),'oversize-vs-valid-long-window'],
 'review-priority':['Identical aggregate and peak can require review of different slots.','总量与峰值相同也可能需要复核不同时段。',variant({},w(reading(peaked)),fact(peaked)),variant({},w(reading(relocated)),fact(relocated)),'same-aggregate-relocated-peak'],
 'handoff':['Distinguish a missing current rule from verified below-threshold readings.','交接时区分规则缺失与已核定无超限。',bad({},w(reading(balanced),[]),U,'RULE_UNRESOLVED'),variant({},w(reading(balanced)),fact(balanced)),'missing-rule-vs-complete']
 };
 const [en,zh,a,b,cluster]=cases[f.stratum];return {question:f.language==='en'?en:zh,variants:[a,b],cluster,shape:{slots:length,changedPosition:pos,secondPosition:other}};
}
const defs=[
 ['transport-logistics','r55-transport',transport,TransportPlanningElement,{routes:'src TEXT,dst TEXT,distance INTEGER,minutes INTEGER,capacity INTEGER,openFrom INTEGER,openUntil INTEGER'}],
 ['energy-monitoring','r55-energy',energy,EnergyMonitoringElement,{meter_rules:'meter TEXT,threshold INTEGER',meter_readings:'meter TEXT,slot INTEGER,reading INTEGER,unit TEXT'}]
];
const results=[];
for(const [domain,dir,generate,Element,schemas] of defs){
 const plan=read(dir,'family-plan.json'),old=['pilot-01-','pilot-02-'].flatMap(p=>read(dir,p+'inputs.json')),oldRefs=['pilot-01-','pilot-02-'].flatMap(p=>read(dir,p+'references.json')),oldWorlds={...read(dir,'pilot-01-host-worlds.json'),...read(dir,'pilot-02-host-worlds.json')};
 assert.equal(old.length,120);const rows=[],refs=[],worlds={},actual=[];
 for(const split of ['train','cal','dev']){
  const slots=plan.splits[split].families.filter(f=>plan.splits[split].pilotIds.includes(f.id));
  for(const [i,f] of slots.entries()){
   if(split==='train'&&i<60)continue;
   const s=generate(split,f,i);
   for(const [j,v] of s.variants.entries()){
    const id=f.id+'-'+f.variants[j],task={question:s.question,language:f.language,request:clean(v.request)};
    rows.push({id,family:f.id,split,stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:tenant,task});
    worlds[id]=clean(v.world);refs.push({id,family:f.id,expectedStatus:v.ref.status,...(v.ref.facts?{expectedFacts:v.ref.facts}:{expectedReason:v.ref.reason}),mechanism:f.stratum,mechanismCluster:domain+'/'+s.cluster,sourceShape:s.shape,sourceRegime:split,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'});
   }
  }
 }
 assert.equal(rows.length,330);
 const all=[...old,...rows],allRefs=[...oldRefs,...refs],allWorlds={...oldWorlds,...worlds};
 const inspection=inspect(plan,all,allRefs,allWorlds);assert.deepEqual(inspection.splits,{train:300,cal:50,dev:100});
 const pairGroups=new Map(),familyGroups=new Map();
 for(const r of all){if(!familyGroups.has(r.family))familyGroups.set(r.family,[]);familyGroups.get(r.family).push(r)}
 for(const [id,rs] of familyGroups){assert.equal(rs.length,2);const k=digest(rs.map(r=>digest([r.task.request,allWorlds[r.id]])).sort());if(!pairGroups.has(k))pairGroups.set(k,[]);pairGroups.get(k).push(id)}
 const exactPairCollisions=[...pairGroups.values()].filter(g=>g.length>1);assert.equal(exactPairCollisions.length,0);
 const shapeSets=Object.fromEntries(['train','cal','dev'].map(split=>[split,[...new Set(refs.filter((r,i)=>rows[i].split===split).map(r=>r.sourceShape.nodes??r.sourceShape.slots))].sort((a,b)=>a-b)]));
 assert(!shapeSets.train.some(x=>shapeSets.cal.includes(x)||shapeSets.dev.includes(x))&&!shapeSets.cal.some(x=>shapeSets.dev.includes(x)));
 for(const [i,row] of rows.entries()){
  const ref=refs[i],world=worlds[row.id],tmp=mkdtempSync(join(tmpdir(),'dh-r55-pilot-'));let db;
  try{
   db=new SQLiteDatabaseElement(join(tmp,'source.sqlite'));db.transaction(tx=>{for(const [t,schema] of Object.entries(schemas)){tx.run('CREATE TABLE '+t+' (tenant TEXT,revision TEXT,'+schema+')',[]);for(const r of world.tables[t])tx.run('INSERT INTO '+t+' VALUES ('+Array(r.length+2).fill('?').join(',')+')',[tenant,revision,...r])}});
   const snap=()=>Object.fromEntries(Object.keys(schemas).map(t=>[t,db.select('SELECT * FROM '+t+' ORDER BY rowid',[],128)]));
   const before=snap(),result=await new Element(db,tenant,revision).run(row.task.request);
   assert.equal(result.status,ref.expectedStatus,row.id);if(result.status===C)assert.deepEqual(result.value,ref.expectedFacts,row.id);else{assert.equal(result.reason.code,ref.expectedReason,row.id);assert(!Object.hasOwn(result,'value'))}
   assert.deepEqual(snap(),before,row.id);
   actual.push({id:row.id,result,normalized:{caseId:row.id,status:result.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(row.task.request),worldDigest:digest(world),resultDigest:digest(result)},...(result.status===C?{facts:result.value}:{reasonCode:result.reason.code})},sourceUnchanged:true});
  }finally{db?.close();rmSync(tmp,{recursive:true,force:true})}
 }
 const receipt={schema:'dh-r55-expanded-pilot-candidate/v1',status:'MECHANICAL_PILOT_REALIZED_NOT_SEALED_OR_SCORED',domain,cases:rows.length,families:165,actualWorkflowExecutions:actual.length,inspection,exactPairCollisions,sourceShapeRegimes:shapeSets,mechanismClusters:[...new Set(refs.map(r=>r.mechanismCluster))],semanticIndependence:'NOT_ESTABLISHED_SHARED_RULE_AND_MECHANISM_CLUSTERS',devScored:0,modelCalls:0,heldout:'NOT_READ',rows:actual};
 for(const [n,v] of [['pilot-03-inputs.json',rows],['pilot-03-references.json',refs],['pilot-03-host-worlds.json',worlds],['pilot-03-native-check.json',receipt]])write(dir,n,v);
 results.push({domain,newCases:rows.length,actual:actual.length,total:inspection.cases,splits:inspection.splits,shapeSets,exactPairCollisions:exactPairCollisions.length,requestGroups:inspection.crossSplitRequestGroups.length,questionGroups:inspection.crossSplitQuestionGroups.length});
}
console.log(JSON.stringify(results));
