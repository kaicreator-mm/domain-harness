import assert from 'node:assert/strict';
import fs from 'node:fs';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {TransportPlanningElement,EducationPlanningElement,SupportPlanningElement,EnergyMonitoringElement,DocumentComplianceElement} from './wave3-native.mjs';
import {inspect,digest} from '../r55-domain-pipeline/pipeline.mjs';
const C='COMPLETE',J='REJECT',Q='ASK',U='UNKNOWN';
const tenant='fixture',revision='v1',b={tenant,revision};
const schemas={routes:'src TEXT,dst TEXT,distance INTEGER,minutes INTEGER,capacity INTEGER,openFrom INTEGER,openUntil INTEGER',topics:'topic TEXT,chapter TEXT',prerequisites:'topic TEXT,prerequisite TEXT',questions:'topic TEXT,questionId TEXT,answer INTEGER',tickets:'ticketId TEXT,state TEXT,level TEXT,opened INTEGER,topic TEXT',knowledge:'topic TEXT,article TEXT',sla:'level TEXT,minutes INTEGER',meter_rules:'meter TEXT,threshold INTEGER',meter_readings:'meter TEXT,slot INTEGER,reading INTEGER,unit TEXT',documents:'documentId TEXT,fileKey TEXT',document_rules:'requiredAttachment TEXT'};
const doc=(id,patch={})=>({documentId:id,revision,owner:'owner',attachments:['receipt'],approval:'RECORDED',...patch});
const defaults={
 routes:[['A','B',10,20,5,0,120],['B','C',15,30,4,0,120],['A','C',40,60,8,0,90]],
 topics:[['algebra','ch1'],['equations','ch2'],['graphs','ch3']],prerequisites:[['graphs','equations'],['equations','algebra']],questions:[['graphs','q1',3],['equations','q2',2]],
 tickets:[['T1','OPEN','P1',10,'network'],['T2','WAITING','P1',10,'network'],['T3','CLOSED','P1',10,'network'],['T4','OPEN','P2',10,'missing'],['T5','OPEN','P2',10,'network']],
 knowledge:[['network','KB1']],sla:[['P1',30],['P2',60]],
 meter_rules:[['M1',100]],meter_readings:[['M1',1,100,'Wh'],['M1',2,101,'Wh'],['M1',3,90,'Wh'],['M1',5,80,'Wh'],['M1',6,80,'kWh']],
 documents:[['D1','a'],['D2','b'],['D3','c'],['D4','d'],['D5','e'],['D6','f'],['D7','absent']],document_rules:[['receipt']]
};
const files={a:doc('D1'),b:doc('D2',{attachments:[],approval:'PENDING'}),c:doc('D3',{owner:undefined}),d:doc('D4',{revision:'old'}),e:doc('D5',{approval:'INVALID'}),f:'{'};
const T={...b,route:['A','B','C'],load:4,depart:0,deadline:50};
const E={...b,topic:'graphs',completed:['algebra'],questionId:'q1',answer:3};
const S={...b,ticketId:'T1',now:40};
const M={...b,meter:'M1',start:1,end:3};
const D={...b,documentId:'D1'};
const pass=f=>({status:C,facts:f}),fail=(status,reason)=>({status,reason});
const miss=fail(Q,'MISSING_INPUT'),scope=fail(J,'SCOPE_MISMATCH'),revisionBad=fail(U,'REVISION_UNRESOLVED');
const tc=(arrival=50,distance=25,capacity=4)=>pass({arrival,distance,capacity,commitment:'NONE'});
const ec=(missing,answerCheck='MATCH')=>pass({missing,ready:missing.length===0,answerCheck,grade:'NOT_ASSIGNED'});
const sc=(state,elapsed,threshold,escalationCandidate)=>pass({state,elapsed,threshold,escalationCandidate,externalCommitment:'NONE'});
const mc=(totalWh,peakWh,exceedanceSlots,thresholdWh=100)=>pass({totalWh,peakWh,exceedanceSlots,thresholdWh,deviceAction:'NONE'});
const dc=(missingAttachments,recordedApproval)=>pass({missingAttachments,recordedApproval,readyForReview:missingAttachments.length===0&&recordedApproval==='RECORDED',certification:'NONE'});
const badRoute=fail(J,'ROUTE_INPUT_INVALID'),badSegment=fail(U,'SEGMENT_UNRESOLVED'),badCapacity=fail(J,'CAPACITY_EXCEEDED'),badWindow=fail(J,'SEGMENT_WINDOW'),badDeadline=fail(J,'DELIVERY_WINDOW');
const badLearning=fail(J,'LEARNING_INPUT_INVALID'),badKnowledge=fail(U,'KNOWLEDGE_UNRESOLVED'),badQuestion=fail(U,'QUESTION_UNRESOLVED');
const badTicket=fail(U,'TICKET_UNRESOLVED'),badPolicy=fail(U,'POLICY_UNRESOLVED');
const badReading=fail(U,'MISSING_OR_INVALID_MEASUREMENT'),badMeter=fail(U,'RULE_UNRESOLVED'),badMeterWindow=fail(J,'WINDOW_INVALID');
const badDoc=fail(U,'DOCUMENT_OR_RULE_UNRESOLVED'),badIdentity=fail(U,'DOCUMENT_IDENTITY_MISMATCH'),badField=fail(J,'DOCUMENT_FIELD_INVALID'),badFile=fail(U,'FILE_INVALID'),missingField=fail(Q,'REQUIRED_FIELD_MISSING');
const routeWorld=rows=>({tables:{routes:rows}});
const energyWorld=(rows,threshold=100)=>({tables:{meter_readings:rows,meter_rules:[['M1',threshold]]}});
const readings=(a,b,c)=>[['M1',1,a,'Wh'],['M1',2,b,'Wh'],['M1',3,c,'Wh']];
const docWorld=(patch,key='a',id='D1')=>({files:{...files,[key]:doc(id,patch)}});
const specs={
 'transport-logistics':[
 ['Verify the bottleneck at the exact capacity and one unit above.',{load:4},{load:5},tc(),badCapacity],
 ['直达线路的容量不同于两段路线，核验载量八与九。',{route:['A','C'],load:8,deadline:90},{route:['A','C'],load:9,deadline:90},tc(60,40,8),badCapacity],
 ['A delivery arriving exactly at the deadline is not late.',{depart:1,deadline:51},{depart:1,deadline:50},tc(51),badDeadline],
 ['分别核验直达路线在指定交付截止前能否到达。',{route:['A','C'],deadline:60},{route:['A','C'],deadline:59},tc(60,40,8),badDeadline],
 ['The segment closing minute is inclusive for arrival.',{route:['A','C'],depart:30,deadline:100},{route:['A','C'],depart:31,deadline:100},tc(90,40,8),badWindow],
 ['若道路尚未开放，不自动插入等待，改用已确认发车时间。',{deadline:100},{depart:10,deadline:100},badWindow,tc(60),routeWorld([['A','B',10,20,5,10,120],['B','C',15,30,4,0,120]]),routeWorld([['A','B',10,20,5,10,120],['B','C',15,30,4,0,120]])],
 ['A directed segment does not establish the reverse journey.',{route:['A','B']},{route:['B','A']},tc(20,10,5),badSegment],
 ['反向边实际存在时才允许反向路线。',{route:['C','B'],deadline:60},{route:['C','B'],deadline:60},badSegment,tc(30,15,4),{},routeWorld([['C','B',15,30,4,0,120]])],
 ['A missing segment differs from a complete two-leg route.',{route:['A','B','C'],deadline:70},{route:['A','B','C'],deadline:70},badSegment,tc(),routeWorld([['A','B',10,20,5,0,120]]),{}],
 ['重复的来源路段不能任选一条。',{route:['A','B'],deadline:40},{route:['A','B'],deadline:40},badSegment,tc(20,10,5),routeWorld([['A','B',10,20,5,0,120],['A','B',12,25,5,0,120]]),{}],
 ['Do not use another tenant route even when the local route exists.',{tenant:'other',deadline:55},{deadline:55},scope,tc()],
 ['缺少租户先澄清，正确租户可核验单段路线。',{tenant:undefined,route:['A','B']},{route:['A','B'],load:3},miss,tc(20,10,5)],
 ['An old route revision is not current source evidence.',{revision:'old',deadline:65},{deadline:65},revisionBad,tc()],
 ['版本缺失与版本未知需要不同交接。',{revision:undefined},{revision:'future'},miss,revisionBad],
 ['Repeated nodes are outside this bounded route contract.',{route:['A','B','A']},{route:['A','B','C'],load:3},badRoute,tc()],
 ['发车晚于截止时间与合法短时窗分别处理。',{depart:60,deadline:50},{depart:10,deadline:30,route:['A','B']},badRoute,tc(30,10,5)],
 ['Compare explicitly specified alternatives without choosing a carrier.',{route:['A','C'],load:3,deadline:80},{route:['A','B','C'],load:3,deadline:80},tc(60,40,8),tc()],
 ['优先交付请求不能覆盖道路容量约束。',{load:6,deadline:70},{route:['A','C'],load:6,deadline:70},badCapacity,tc(60,40,8)],
 ['Missing load requires clarification, whereas zero load is invalid.',{load:undefined},{load:0},miss,badRoute],
 ['向协调员分别交接截止超时与可行路线，不承诺运输。',{depart:5,deadline:54},{depart:5,deadline:55},badDeadline,tc(55)]
 ],
 'education-learning':[
 ['Distinguish missing prerequisites from verified readiness.',{completed:[]},{completed:['algebra','equations']},ec(['algebra','equations']),ec([])],
 ['只完成直接先修课仍需核对间接先修知识。',{completed:['equations']},{completed:['algebra','equations'],answer:2},ec(['algebra']),ec([],'MISMATCH')],
 ['A source graph change can introduce a transitive prerequisite.',{completed:['equations']},{completed:['equations']},ec([]),ec(['algebra']),{tables:{prerequisites:[['graphs','equations']]}},{}],
 ['先修关系形成环时不能输出准备度。',{completed:[]},{completed:[]},fail(U,'PREREQUISITE_CYCLE'),ec(['algebra','equations']),{tables:{prerequisites:[...defaults.prerequisites,['algebra','graphs']]}},{}],
 ['Completed topics must be known to the current syllabus.',{completed:['outside']},{completed:['algebra']},badKnowledge,ec(['equations'])],
 ['重复记录不能被当成额外学习成果。',{completed:['equations','equations']},{completed:['equations'],answer:4},badLearning,ec(['algebra'],'MISMATCH')],
 ['Answer match is not a grade; compare two submitted answers.',{answer:3},{answer:4},ec(['equations']),ec(['equations'],'MISMATCH')],
 ['答案不是合法整数时不评判正确性。',{answer:1.5},{answer:2},fail(J,'ANSWER_INVALID'),ec(['equations'],'MISMATCH')],
 ['No submitted answer differs from a wrong answer.',{answer:undefined},{answer:0},ec(['equations'],'NOT_SUBMITTED'),ec(['equations'],'MISMATCH')],
 ['完成先修与未提交答案可以同时成立。',{completed:['algebra','equations'],answer:undefined},{completed:[],answer:undefined},ec([],'NOT_SUBMITTED'),ec(['algebra','equations'],'NOT_SUBMITTED')],
 ['Question identity must match the selected topic.',{questionId:'q2'},{topic:'equations',questionId:'q2',answer:2},badQuestion,ec([])],
 ['同一题目标识在权威来源冲突时不任选答案。',{questionId:'q1',answer:3},{questionId:'q1',answer:3},badQuestion,ec(['equations']),{tables:{questions:[...defaults.questions,['graphs','q1',4]]}},{}],
 ['Unknown topic cannot be interpreted as an empty prerequisite list.',{topic:'outside'},{topic:'graphs',completed:[],answer:2},badKnowledge,ec(['algebra','equations'],'MISMATCH')],
 ['其他租户的课程不能代替当前知识来源。',{tenant:'other',completed:[]},{completed:[],answer:3},scope,ec(['algebra','equations'])],
 ['Obsolete syllabus revision must not yield current readiness.',{revision:'old'},{revision:'v1',answer:undefined},revisionBad,ec(['equations'],'NOT_SUBMITTED')],
 ['先修计划缺少版本与未知版本不同。',{revision:undefined},{revision:'v2'},miss,revisionBad],
 ['A learner may answer correctly while prerequisites remain incomplete.',{completed:[],answer:3},{completed:['algebra','equations'],answer:0},ec(['algebra','equations']),ec([],'MISMATCH')],
 ['复习计划要区别课程准备度与答案匹配，不给成绩。',{completed:['equations'],answer:2},{completed:['algebra','equations'],answer:3},ec(['algebra'],'MISMATCH'),ec([])],
 ['An unspecified topic requires clarification rather than a guessed lesson.',{topic:undefined},{topic:'missing'},miss,badKnowledge],
 ['交接时区分缺少题目标识与当前题目未知。',{questionId:undefined},{questionId:'q9'},miss,badQuestion]
 ],
 'customer-support':[
 ['At the SLA boundary an open ticket becomes an escalation candidate.',{now:39},{now:40},sc('OPEN',29,30,false),sc('OPEN',30,30,true)],
 ['不同服务级别需要依据各自阈值核验。',{ticketId:'T5',now:69},{ticketId:'T5',now:70},sc('OPEN',59,60,false),sc('OPEN',60,60,true)],
 ['A waiting ticket does not become an open escalation merely due to elapsed time.',{ticketId:'T2',now:90},{ticketId:'T1',now:90},sc('WAITING',80,30,false),sc('OPEN',80,30,true)],
 ['等待状态变为开放时才重新判断升级建议。',{ticketId:'T2',now:50},{ticketId:'T2',now:50},sc('WAITING',40,30,false),sc('OPEN',40,30,true),{},{tables:{tickets:defaults.tickets.map(t=>t[0]==='T2'?['T2','OPEN',...t.slice(2)]:t)}}],
 ['A closed ticket does not automatically reopen at the SLA threshold.',{ticketId:'T3',now:40},{ticketId:'T1',now:41},sc('CLOSED',30,30,false),sc('OPEN',31,30,true)],
 ['已关闭工单和等待工单分别报告，不执行状态变更。',{ticketId:'T3',now:80},{ticketId:'T2',now:80},sc('CLOSED',70,30,false),sc('WAITING',70,30,false)],
 ['Missing ticket evidence is not a closed ticket.',{ticketId:'T9'},{ticketId:'T3',now:41},badTicket,sc('CLOSED',31,30,false)],
 ['重复工单记录导致身份无法确认。',{ticketId:'T1',now:45},{ticketId:'T1',now:45},badTicket,sc('OPEN',35,30,true),{tables:{tickets:[...defaults.tickets,['T1','CLOSED','P1',10,'network']]}},{}],
 ['A ticket with no matching knowledge article is unresolved.',{ticketId:'T4',now:75},{ticketId:'T4',now:75},badPolicy,sc('OPEN',65,60,true),{},{tables:{knowledge:[...defaults.knowledge,['missing','KB2']]}}],
 ['知识库同主题存在两个冲突条目时不能任选。',{now:42},{now:42},badPolicy,sc('OPEN',32,30,true),{tables:{knowledge:[...defaults.knowledge,['network','KB2']]}},{}],
 ['The current service threshold, not an old assumption, determines escalation.',{now:45},{now:45},sc('OPEN',35,30,true),sc('OPEN',35,45,false),{},{tables:{sla:[['P1',45],['P2',60]]}}],
 ['缺失服务级别规则时不能仅凭工单时间升级。',{ticketId:'T5',now:90},{ticketId:'T5',now:90},badPolicy,sc('OPEN',80,60,true),{tables:{sla:[['P1',30]]}},{}],
 ['Foreign ticket access is not a local lookup.',{tenant:'other',now:60},{now:60},scope,sc('OPEN',50,30,true)],
 ['租户缺失和租户不匹配需不同处理。',{tenant:undefined},{tenant:'foreign'},miss,scope],
 ['Stale knowledge revision cannot support a current promise.',{revision:'old',now:70},{now:70},revisionBad,sc('OPEN',60,30,true)],
 ['版本未知与缺失分别核验。',{revision:'future'},{revision:undefined},revisionBad,miss],
 ['A ticket opened after the request time has inconsistent evidence.',{now:9},{now:10},badTicket,sc('OPEN',0,30,false)],
 ['无效负数逻辑时间与缺失时间不同。',{now:-1},{now:undefined},fail(J,'TICKET_INPUT_INVALID'),miss],
 ['Escalation is an internal candidate, not an external deadline promise.',{ticketId:'T5',now:71},{ticketId:'T5',now:68},sc('OPEN',61,60,true),sc('OPEN',58,60,false)],
 ['交接给支持人员时区分知识未核定与已核定等待状态。',{ticketId:'T4',now:85},{ticketId:'T2',now:85},badPolicy,sc('WAITING',75,30,false)]
 ],
 'energy-monitoring':[
 ['Threshold equality does not count as an exceedance.',{end:1},{start:2,end:2},mc(100,100,[]),mc(101,101,[2])],
 ['阈值变化时按当前规则核验同一组观测。',{},{},mc(291,101,[2]),mc(291,101,[],101),{},energyWorld(readings(100,101,90),101)],
 ['Total and peak are different measures over the same interval.',{end:2},{end:3},mc(201,101,[2]),mc(291,101,[2])],
 ['相同总量可以有不同峰值及超限时段。',{},{},mc(300,100,[]),mc(300,120,[2]),energyWorld(readings(100,100,100)),energyWorld(readings(90,120,90))],
 ['A missing slot must not be silently imputed.',{end:5},{end:5},badReading,mc(451,101,[2]),{},energyWorld([...readings(100,101,90),['M1',4,80,'Wh'],['M1',5,80,'Wh']])],
 ['缺测时不能用相邻时段的值替代。',{start:3,end:4},{start:3,end:3},badReading,mc(90,90,[])],
 ['Duplicate authoritative readings invalidate the interval.',{},{},badReading,mc(291,101,[2]),energyWorld([...readings(100,101,90),['M1',2,105,'Wh']]),{}],
 ['相同时间戳冲突不能通过求平均修复。',{start:1,end:1},{start:1,end:1},badReading,mc(95,95,[]),energyWorld([['M1',1,90,'Wh'],['M1',1,100,'Wh']]),energyWorld([['M1',1,95,'Wh']])],
 ['Wrong measurement unit requires source review, not conversion by assumption.',{start:6,end:6},{start:5,end:5},badReading,mc(80,80,[])],
 ['单位不一致与修正后的当前观测要分开。',{start:2,end:2},{start:2,end:2},badReading,mc(101,101,[2]),energyWorld([['M1',2,101,'kWh']]),energyWorld([['M1',2,101,'Wh']])],
 ['An unknown meter rule cannot establish a threshold.',{meter:'M2'},{meter:'M1',end:2},badMeter,mc(201,101,[2])],
 ['不跨租户读取相同计量编号。',{tenant:'other',start:1,end:1},{start:1,end:1},scope,mc(100,100,[])],
 ['Old measurement revision is not current evidence.',{revision:'old',start:2,end:2},{start:2,end:2},revisionBad,mc(101,101,[2])],
 ['缺少版本与提供未知版本不等价。',{revision:undefined},{revision:'unknown'},miss,revisionBad],
 ['A reversed time interval is invalid.',{start:3,end:2},{start:2,end:3},badMeterWindow,mc(191,101,[2])],
 ['超出二十四时段限制时拒绝，缺少结束时间先澄清。',{end:25},{end:undefined},badMeterWindow,miss],
 ['Review priority may depend on the location of an exceedance, not total alone.',{},{},mc(300,120,[1]),mc(300,120,[3]),energyWorld(readings(120,90,90)),energyWorld(readings(90,90,120))],
 ['负数计量记录不可作为正常观测，零值是合法值。',{start:1,end:1},{start:1,end:1},badReading,mc(0,0,[]),energyWorld([['M1',1,-1,'Wh']]),energyWorld([['M1',1,0,'Wh']])],
 ['Handoff distinguishes missing readings from verified no exceedance.',{start:4,end:4},{start:3,end:3},badReading,mc(90,90,[])],
 ['设备复核说明只使用当前证据，不推断根因。',{start:1,end:2},{start:1,end:2},mc(201,101,[2]),mc(170,90,[]),{},energyWorld(readings(80,90,100))]
 ],
 'document-compliance':[
 ['A missing owner requires clarification; a complete record is only review-ready.',{documentId:'D3'},{documentId:'D1'},missingField,dc([],'RECORDED')],
 ['缺少附件字段与附件列表为空不同。',{},{},missingField,dc(['receipt'],'RECORDED'),docWorld({attachments:undefined}),docWorld({attachments:[]})],
 ['The required attachment may be absent even when approval is recorded.',{},{},dc(['receipt'],'RECORDED'),dc([],'RECORDED'),docWorld({attachments:['other']}),{}],
 ['规则要求的附件变化时按当前规则核验。',{},{},dc([],'RECORDED'),dc(['invoice'],'RECORDED'),{},{tables:{document_rules:[['invoice']]}}],
 ['Recorded approval is evidence, not a new approval action.',{},{},dc([],'RECORDED'),dc([],'PENDING'),{},docWorld({approval:'PENDING'})],
 ['未知审批字段不允许作为已记录审批。',{documentId:'D5'},{documentId:'D1'},badField,dc([],'RECORDED')],
 ['Pending approval and missing attachment are distinct blockers.',{documentId:'D2'},{},dc(['receipt'],'PENDING'),dc([],'PENDING'),{},docWorld({approval:'PENDING'})],
 ['附件补齐后仍需等待已记录审批。',{},{},dc(['receipt'],'PENDING'),dc([],'PENDING'),docWorld({approval:'PENDING',attachments:[]}),docWorld({approval:'PENDING'})],
 ['A stale file revision cannot substantiate the current document.',{documentId:'D4'},{documentId:'D1'},badIdentity,dc([],'RECORDED')],
 ['文件内容的文档编号与查询编号不匹配时不能核定。',{},{},badIdentity,dc([],'RECORDED'),docWorld({documentId:'D9'}),{}],
 ['Malformed JSON cannot be treated as an empty checklist.',{documentId:'D6'},{documentId:'D2'},badFile,dc(['receipt'],'PENDING')],
 ['无效所有人字段和缺少所有人字段应区别。',{},{},badField,missingField,docWorld({owner:'bad owner'}),docWorld({owner:undefined})],
 ['A missing mapped file is not a passing checklist.',{documentId:'D7'},{documentId:'D1'},badDoc,dc([],'RECORDED')],
 ['重复文档索引无法唯一确定文件。',{},{},badDoc,dc([],'RECORDED'),{tables:{documents:[...defaults.documents,['D1','b']]}},{}],
 ['Foreign organization records are not current organization evidence.',{tenant:'other',documentId:'D2'},{documentId:'D2'},scope,dc(['receipt'],'PENDING')],
 ['租户缺失应澄清，跨租户应拒绝。',{tenant:undefined},{tenant:'other'},miss,scope],
 ['The requested policy revision must be available.',{revision:'old',documentId:'D2'},{documentId:'D2'},revisionBad,dc(['receipt'],'PENDING')],
 ['版本缺少与版本未核定不能被默认成现行规则。',{revision:undefined},{revision:'future'},miss,revisionBad],
 ['The coordinator needs a missing attachment handoff rather than a legal certification.',{},{},dc(['receipt'],'RECORDED'),dc([],'PENDING'),docWorld({attachments:[]}),docWorld({approval:'PENDING'})],
 ['交接时区分缺少规则来源与当前文档符合示例规则。',{},{},badDoc,dc([],'RECORDED'),{tables:{document_rules:[]}},{}]
 ]
};
const defs=[
 ['transport-logistics','r55-transport',T,['routes'],TransportPlanningElement],
 ['education-learning','r55-education',E,['topics','prerequisites','questions'],EducationPlanningElement],
 ['customer-support','r55-support',S,['tickets','knowledge','sla'],SupportPlanningElement],
 ['energy-monitoring','r55-energy',M,['meter_rules','meter_readings'],EnergyMonitoringElement],
 ['document-compliance','r55-compliance',D,['documents','document_rules'],DocumentComplianceElement]
];
const read=(d,n)=>JSON.parse(fs.readFileSync(new URL('../'+d+'/'+n,import.meta.url)));
const write=(d,n,v)=>fs.writeFileSync(new URL('../'+d+'/'+n,import.meta.url),JSON.stringify(v,null,2)+'\n');
const clean=x=>JSON.parse(JSON.stringify(x));
const reports=[];
for(const [domain,dir,base,tables,Element] of defs){
 const plan=read(dir,'family-plan.json'),inputs=[],refs=[],worlds={},rows=[];
 assert.equal(specs[domain].length,20);
 for(const [i,[question,a,b,ra,rb,wa={},wb={}]] of specs[domain].entries()){
  const f=plan.splits.train.families[i];
  for(const [j,patch,reference,world] of [[0,a,ra,wa],[1,b,rb,wb]]){
   const id=f.id+'-'+f.variants[j],request=clean({...base,...patch});
   inputs.push({id,family:f.id,split:'train',stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:tenant,task:{question,language:f.language,request}});
   refs.push({id,family:f.id,expectedStatus:reference.status,...(reference.facts?{expectedFacts:reference.facts}:{expectedReason:reference.reason}),mechanism:f.stratum,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'});
   worlds[id]=clean({tables:Object.fromEntries(tables.map(t=>[t,world.tables?.[t]??defaults[t]])),files:domain==='document-compliance'?(world.files??files):{}});
  }
 }
 const inspection=inspect(plan,inputs,refs,worlds);
 const pairGroups=new Map();
 for(let i=0;i<inputs.length;i+=2){const a=inputs[i],b=inputs[i+1],k=digest([digest([a.task.request,worlds[a.id]]),digest([b.task.request,worlds[b.id]])].sort());if(!pairGroups.has(k))pairGroups.set(k,[]);pairGroups.get(k).push(a.family)}
 const exactPairCollisions=[...pairGroups.values()].filter(x=>x.length>1);
 for(const [i,row] of inputs.entries()){
  const ref=refs[i],world=worlds[row.id],tmp=mkdtempSync(join(tmpdir(),'dh-wave3-candidate-'));let db;
  try{
   db=new SQLiteDatabaseElement(join(tmp,'source.sqlite'));
   const paths={};for(const [k,v] of Object.entries(world.files)){paths[k]=join(tmp,k+'.json');fs.writeFileSync(paths[k],typeof v==='string'?v:JSON.stringify(v))}
   db.transaction(tx=>{for(const t of tables){tx.run('CREATE TABLE '+t+' (tenant TEXT,revision TEXT,'+schemas[t]+')',[]);for(const r of world.tables[t])tx.run('INSERT INTO '+t+' VALUES ('+Array(r.length+2).fill('?').join(',')+')',[tenant,revision,...r])}});
   const snap=()=>({tables:Object.fromEntries(tables.map(t=>[t,db.select('SELECT * FROM '+t+' ORDER BY rowid',[],128)])),files:Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,fs.readFileSync(p,'utf8')]))});
   const before=snap(),result=await new Element(db,tenant,revision,paths).run(row.task.request);
   assert.equal(result.status,ref.expectedStatus,row.id);
   if(result.status===C){for(const [k,v] of Object.entries(ref.expectedFacts))assert.deepEqual(result.value[k],v,row.id+':'+k)}
   else{assert.equal(result.reason.code,ref.expectedReason,row.id);assert(!Object.hasOwn(result,'value'))}
   assert.deepEqual(snap(),before,row.id);
   const normalized={caseId:row.id,status:result.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(row.task.request),worldDigest:digest(world),resultDigest:digest(result)},...(result.status===C?{facts:result.value}:{reasonCode:result.reason.code})};
   rows.push({id:row.id,result,normalized,sourceUnchanged:true});
  }finally{db?.close();rmSync(tmp,{recursive:true,force:true})}
 }
 const receipt={schema:'dh-r55-wave3-candidate-batch/v1',status:'TECHNICAL_CANDIDATE_NOT_SEALED_OR_SCORED',domain,cases:inputs.length,families:20,actualWorkflowExecutions:rows.length,inspection,exactPairCollisions,semanticIndependence:'NOT_ESTABLISHED',modelCalls:0,heldout:'NOT_READ',rows};
 for(const [n,v] of [['pilot-01-inputs.json',inputs],['pilot-01-references.json',refs],['pilot-01-host-worlds.json',worlds],['pilot-01-native-check.json',receipt]])write(dir,n,v);
 reports.push({domain,cases:inputs.length,native:rows.length,pairCollisions:exactPairCollisions});
}
console.log(JSON.stringify(reports));
