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
// Two source regimes per explicitly named causal contrast; both remain in TRAIN.
// These are stress variants, not independent latent mechanisms.
const newSpec=(domain,i)=>{
 const k=Math.floor(i/20),j=i%20,n=k+1;
 const pair=(cluster,q,a,b,ra,rb,wa={},wb={})=>({cluster,spec:[q,a,b,ra,rb,wa,wb]});
 const rw=(rows)=>({tables:{routes:rows}});
 const ew=(prerequisites,topics=defaults.topics,questions=defaults.questions)=>({tables:{topics,prerequisites,questions}});
 const sw=(tickets,knowledge=defaults.knowledge,sla=defaults.sla)=>({tables:{tickets,knowledge,sla}});
 const dw=(d,rule='receipt',key='a')=>({tables:{documents:[['D1',key]],document_rules:[[rule]]},files:{[key]:d}});
 const path=[['A','B',12+n,15+n,6+n,0,140],['B','C',20+n,25+n,3+n,0,140]];
 const arrival=40+2*n,dist=32+2*n,cap=3+n;
 const route={route:['A','B','C'],load:cap,depart:0,deadline:arrival+10};
 const direct={route:['A','B'],load:cap,depart:0,deadline:100};
 const rworld=rw(path);
 const time=100+n*10,threshold=20+n*10,opened=time-threshold;
 const tick=['T1','OPEN','P1',opened,'network'],sla=[['P1',threshold],['P2',60]];
 const sup=(patch={},knowledge=defaults.knowledge,sl=sla)=>sw([['T1',patch.state??'OPEN',patch.level??'P1',patch.opened??opened,patch.topic??'network']],knowledge,sl);
 const v=100+n*10,rr=(a,b,c)=>energyWorld(readings(a,b,c),v);
 const required=n===1?'invoice':'packing';
 const d0=doc('D1',{attachments:[required],owner:'owner'+n});
 if(domain==='transport-logistics')return [
 pair('bottleneck-regime','Check the constrained leg, not the first leg capacity.',route,{...route,load:cap+1},tc(arrival,dist,cap),badCapacity,rworld,rworld),
 pair('single-leg-capacity','核验首段线路的实际载量上限。',{...direct,load:6+n},{...direct,load:7+n},tc(15+n,12+n,6+n),badCapacity,rworld,rworld),
 pair('deadline-regime','Use the current two-leg travel time at the exact deadline.',{...route,deadline:arrival},{...route,deadline:arrival-1},tc(arrival,dist,cap),badDeadline,rworld,rworld),
 pair('departure-delay','发车延后时重新计算到达时间。',{...route,depart:n,deadline:arrival+n},{...route,depart:n+1,deadline:arrival+n},tc(arrival+n,dist,cap),badDeadline,rworld,rworld),
 pair('second-leg-open','An unopened second leg cannot be treated as available.',route,route,badWindow,tc(arrival,dist,cap),rw([path[0],[...path[1].slice(0,5),16+n,140]]),rworld),
 pair('second-leg-close','第二段关闭时刻不足则拒绝，恰好到达可行。',route,route,badWindow,tc(arrival,dist,cap),rw([path[0],[...path[1].slice(0,6),arrival-1]]),rw([path[0],[...path[1].slice(0,6),arrival]])),
 pair('reverse-source','A directed return leg needs its own current source.',{...direct,route:['B','A']},{...direct,route:['B','A']},badSegment,tc(17+n,13+n,cap),rworld,rw([...path,['B','A',13+n,17+n,cap,0,140]])),
 pair('alternate-direction','确认返程的第二段是否存在，不借用正向边。',{...route,route:['C','B','A']},{...route,route:['C','B','A']},badSegment,tc(arrival,dist,cap),rw([['C','B',20+n,25+n,cap,0,140]]),rw([['C','B',20+n,25+n,cap,0,140],['B','A',12+n,15+n,cap,0,140]])),
 pair('invalid-segment-source','A negative recorded distance invalidates a segment, not merely the estimate.',route,route,badSegment,tc(arrival,dist,cap),rw([[...path[0].slice(0,2),-n,...path[0].slice(3)],path[1]]),rworld),
 pair('second-leg-ambiguous','末段存在冲突来源时无法核定。',route,route,badSegment,tc(arrival,dist,cap),rw([...path,['B','C',31+n,32+n,cap,0,140]]),rworld),
 pair('wrong-scope','The same route under a foreign tenant must not be inspected.',{...route,tenant:'branch'+n},route,scope,tc(arrival,dist,cap),rworld,rworld),
 pair('scope-missing','缺少归属与明确归属下的路线核验不同。',{...direct,tenant:undefined},direct,miss,tc(15+n,12+n,6+n),rworld,rworld),
 pair('stale-scope','A superseded revision must not yield current travel facts.',{...route,revision:'old'+n},route,revisionBad,tc(arrival,dist,cap),rworld,rworld),
 pair('revision-clarify','确认当前路段版本后才可使用。',{...direct,revision:undefined},direct,miss,tc(15+n,12+n,6+n),rworld,rworld),
 pair('invalid-node-shape','A one-node itinerary is not a transport route.',{...route,route:['A']},direct,badRoute,tc(15+n,12+n,6+n),rworld,rworld),
 pair('fractional-load','非整数载量不进入路线核验。',{...route,load:cap+.5},route,badRoute,tc(arrival,dist,cap),rworld,rworld),
 pair('tradeoff','Compare capacity-feasible alternatives with different travel times.',route,{...route,route:['A','C'],deadline:100},tc(arrival,dist,cap),tc(55+n,45+n,cap+1),rw([...path,['A','C',45+n,55+n,cap+1,0,140]]),rw([...path,['A','C',45+n,55+n,cap+1,0,140]])),
 pair('priority-cannot-override','优先级不覆盖末段容量；替代路线需重新核验。',{...route,load:cap+1},{...route,load:cap+1,route:['A','C'],deadline:100},badCapacity,tc(55+n,45+n,cap+1),rw([...path,['A','C',45+n,55+n,cap+1,0,140]]),rw([...path,['A','C',45+n,55+n,cap+1,0,140]])),
 pair('handoff-invalid-time','A negative departure is invalid, while a verified late arrival is infeasible.',{...route,depart:-n},{...route,deadline:arrival-2},badRoute,badDeadline,rworld,rworld),
 pair('handoff-missing-segment','区分缺失路段与当前容量不足。',{...route,load:cap+1},{...route,load:cap+1},badSegment,badCapacity,rw([path[0]]),rworld)
 ][j];
 if(domain==='education-learning'){
 const extra='module'+n,topicRows=[...defaults.topics,[extra,'ch'+(3+n)]],graph=[...defaults.prerequisites,['graphs',extra]],world=ew(graph,topicRows);
 const incomplete=['equations',extra].sort(),all=['algebra','equations',extra];
 const eq=(done,answer='MATCH')=>ec(done,answer);
 return [
 pair('extra-prerequisite','The expanded syllabus adds one prerequisite to the original chain.',{completed:['algebra']},{completed:all},eq(incomplete),eq([]),world,world),
 pair('direct-and-indirect','同时核验间接先修与新增直接先修。',{completed:['equations',extra]},{completed:['algebra',extra]},eq(['algebra']),eq(['equations']),world,world),
 pair('graph-revision-shape','Removing the indirect edge changes readiness without changing the submitted answer.',{completed:['equations',extra]},{completed:['equations',extra]},eq(['algebra']),eq([]),world,ew([['graphs','equations'],['graphs',extra]],topicRows)),
 pair('graph-cycle','新增先修关系不能形成闭环。',{completed:all},{completed:all},fail(U,'PREREQUISITE_CYCLE'),eq([]),ew([...graph,[extra,'graphs']],topicRows),world),
 pair('unknown-completed','A claimed completion outside the syllabus is unresolved.',{completed:[extra,'outside'+n]},{completed:[extra]},badKnowledge,eq(['algebra','equations']),world,world),
 pair('duplicate-completion','重复新增模块的完成记录不能通过。',{completed:[extra,extra]},{completed:all},badLearning,eq([]),world,world),
 pair('item-rule-change','The current item rule, rather than the previous answer, governs the check.',{answer:3+n},{answer:3},eq(incomplete),eq(incomplete,'MISMATCH'),ew(graph,topicRows,[['graphs','q1',3+n]]),ew(graph,topicRows,[['graphs','q1',3+n]])),
 pair('invalid-answer','负数答案超出示例题目支持范围。',{answer:-n},{answer:n},fail(J,'ANSWER_INVALID'),eq(incomplete,'MISMATCH'),world,world),
 pair('answer-absent-ready','An unsubmitted answer does not prevent prerequisite readiness.',{completed:all,answer:undefined},{completed:all,answer:3+n},eq([],'NOT_SUBMITTED'),eq([],'MISMATCH'),world,world),
 pair('answer-absent-incomplete','未提交答案时仍报告新增模块是否缺失。',{completed:['algebra','equations'],answer:undefined},{completed:all,answer:undefined},eq([extra],'NOT_SUBMITTED'),eq([],'NOT_SUBMITTED'),world,world),
 pair('question-topic-mismatch','A new module item cannot verify a different topic.',{questionId:'qx'+n},{topic:extra,questionId:'qx'+n,answer:n},badQuestion,eq([]),ew(graph,topicRows,[...defaults.questions,[extra,'qx'+n,n]]),ew(graph,topicRows,[...defaults.questions,[extra,'qx'+n,n]])),
 pair('question-source-conflict','同一题目在当前来源存在冲突时不判定答案。',{answer:n},{answer:n},badQuestion,eq(incomplete),ew(graph,topicRows,[['graphs','q1',n],['graphs','q1',n+1]]),ew(graph,topicRows,[['graphs','q1',n]])),
 pair('unknown-edge-source','A missing prerequisite topic invalidates the graph even if the learner claims completion.',{completed:all},{completed:all},badKnowledge,eq([]),ew([...graph,['graphs','absent'+n]],topicRows),world),
 pair('foreign-syllabus','其他租户的新增课程不能代替本租户。',{tenant:'foreign'+n,completed:all},{completed:all},scope,eq([]),world,world),
 pair('stale-syllabus','A stale syllabus cannot justify the new prerequisite set.',{revision:'obsolete'+n,completed:all},{completed:all},revisionBad,eq([]),world,world),
 pair('missing-revision','缺少知识版本先澄清，不默认现行。',{revision:undefined,completed:[extra]},{completed:[extra]},miss,eq(['algebra','equations']),world,world),
 pair('correct-not-ready','A matching answer and complete prerequisites are separate facts.',{completed:['algebra','equations'],answer:3},{completed:all,answer:n},eq([extra]),eq([],'MISMATCH'),world,world),
 pair('review-priorities','复习先修与纠正答案需要不同交接。',{completed:['algebra'],answer:3},{completed:all,answer:0},eq(incomplete),eq([],'MISMATCH'),world,world),
 pair('handoff-unknown-item','Missing and unknown question identity have different handoffs.',{questionId:undefined,completed:all},{questionId:'notfound'+n,completed:all},miss,badQuestion,world,world),
 pair('handoff-unknown-topic','区分课程字段缺失与当前课程未找到。',{topic:undefined,completed:[extra]},{topic:'absent'+n,completed:[extra]},miss,badKnowledge,world,world)
 ][j];
 }
 if(domain==='customer-support'){
 const s={ticketId:'T1',now:time},open=sc('OPEN',threshold,threshold,true),world=sup();
 return [
 pair('sla-exact-regime','Apply the current source threshold at equality and one minute below.',{...s,now:time-1},s,sc('OPEN',threshold-1,threshold,false),open,world,world),
 pair('changed-sla','同一工单按当前服务级别阈值核验。',s,s,open,sc('OPEN',threshold,threshold+1,false),world,sup({},defaults.knowledge,[['P1',threshold+1]])),
 pair('wait-state','Waiting and open states differ under the same elapsed time.',s,s,sc('WAITING',threshold,threshold,false),open,sup({state:'WAITING'}),world),
 pair('wait-before','等待状态即使未到阈值也不产生升级建议。',{...s,now:time-2},{...s,now:time-2},sc('WAITING',threshold-2,threshold,false),sc('OPEN',threshold-2,threshold,false),sup({state:'WAITING'}),world),
 pair('closed-state','A closed ticket must not be reopened by the rule.',s,s,sc('CLOSED',threshold,threshold,false),open,sup({state:'CLOSED'}),world),
 pair('closed-late','已关闭工单超时不自动升级为开放。',{...s,now:time+3},{...s,now:time+3},sc('CLOSED',threshold+3,threshold,false),sc('WAITING',threshold+3,threshold,false),sup({state:'CLOSED'}),sup({state:'WAITING'})),
 pair('missing-ticket-world','A missing current ticket does not establish its state.',s,s,badTicket,open,sw([],defaults.knowledge,sla),world),
 pair('conflicting-state','工单状态冲突时不任选一个状态。',s,s,badTicket,open,sw([tick,['T1','WAITING','P1',opened,'network']],defaults.knowledge,sla),world),
 pair('missing-topic-article','A topic without a current article requires source review.',s,s,badPolicy,open,sup({topic:'topic'+n}),sup({topic:'topic'+n},[['topic'+n,'KB'+n]])),
 pair('conflicting-article','知识版本中同主题条目冲突时不能输出升级建议。',s,s,badPolicy,open,sup({},[['network','KB1'],['network','KB2']]),world),
 pair('unsupported-level','An unknown service level is not a default priority.',s,s,badPolicy,open,sup({level:'PX'+n}),world),
 pair('invalid-level-threshold','服务阈值记录为零时规则未核定。',s,s,badPolicy,open,sup({},defaults.knowledge,[['P1',0]]),world),
 pair('scope-foreign','A foreign tenant cannot obtain the current ticket status.',{...s,tenant:'other'+n},s,scope,open,world,world),
 pair('scope-missing','缺少工单所属租户应澄清。',{...s,tenant:undefined},s,miss,open,world,world),
 pair('revision-old','A stale revision cannot establish current SLA evidence.',{...s,revision:'old'+n},s,revisionBad,open,world,world),
 pair('revision-missing','缺少知识版本不同于当前已确认版本。',{...s,revision:undefined},s,miss,open,world,world),
 pair('future-open-time','Future opening time is conflicting evidence; exact opening has zero elapsed.',{...s,now:opened-1},{...s,now:opened},badTicket,sc('OPEN',0,threshold,false),world,world),
 pair('invalid-clock','非整数时间不进入工单查询，缺失时间先澄清。',{...s,now:time+.5},{...s,now:undefined},fail(J,'TICKET_INPUT_INVALID'),miss,world,world),
 pair('handoff-source-versus-wait','A missing SLA source and an observed waiting ticket need different handoffs.',s,s,badPolicy,sc('WAITING',threshold,threshold,false),sup({},defaults.knowledge,[]),sup({state:'WAITING'})),
 pair('handoff-threshold','交接时区分候选升级与等待状态，不承诺外部时限。',{...s,now:time+1},{...s,now:time+1},sc('OPEN',threshold+1,threshold,true),sc('WAITING',threshold+1,threshold,false),world,sup({state:'WAITING'}))
 ][j];
 }
 if(domain==='energy-monitoring'){
 const m={start:1,end:3},world=rr(v,v+1,v-1),total=3*v;
 const aggregate=mc(total,v+1,[2],v),read1=(value,unit='Wh')=>energyWorld([['M1',1,value,unit]],v);
 return [
 pair('threshold-equality','At the current threshold equality is not an exceedance.',{end:1},{start:2,end:2},mc(v,v,[],v),mc(v+1,v+1,[2],v),world,world),
 pair('threshold-revision','阈值提高后重新核验同一组观测。',m,m,aggregate,mc(total,v+1,[],v+1),world,energyWorld(readings(v,v+1,v-1),v+1)),
 pair('sum-vs-peak','A two-slot sum differs from the full interval sum.',{end:2},m,mc(2*v+1,v+1,[2],v),aggregate,world,world),
 pair('same-sum-peak','总量相同并不保证峰值相同。',m,m,mc(total,v,[],v),mc(total,v+2,[1],v),rr(v,v,v),rr(v+2,v-1,v-1)),
 pair('missing-middle','Missing middle slot cannot be inferred from adjacent slots.',m,m,badReading,aggregate,energyWorld([['M1',1,v,'Wh'],['M1',3,v-1,'Wh']],v),world),
 pair('missing-end','缺少末段与完整区间的统计结果不同。',m,m,badReading,aggregate,energyWorld([['M1',1,v,'Wh'],['M1',2,v+1,'Wh']],v),world),
 pair('duplicate-first','Duplicate start slot invalidates the interval.',m,m,badReading,aggregate,energyWorld([...readings(v,v+1,v-1),['M1',1,v+2,'Wh']],v),world),
 pair('duplicate-end','末段重复不能通过取平均解决。',m,m,badReading,aggregate,energyWorld([...readings(v,v+1,v-1),['M1',3,v-2,'Wh']],v),world),
 pair('wrong-unit','A wrong unit is unresolved even if the number is within the threshold.',{end:1},{end:1},badReading,mc(v,v,[],v),read1(v,'kWh'),read1(v)),
 pair('negative-value','负数观测与合法零值分别处理。',{end:1},{end:1},badReading,mc(0,0,[],v),read1(-n),read1(0)),
 pair('unknown-meter','A different meter needs its own rule.',{meter:'other'+n},m,badMeter,aggregate,world,world),
 pair('duplicate-rule','同一计量编号存在冲突阈值时不能任选。',m,m,badMeter,aggregate,{tables:{meter_rules:[['M1',v],['M1',v+1]],meter_readings:readings(v,v+1,v-1)}},world),
 pair('revision-old','Old measurement revision is not current evidence.',{revision:'old'+n},m,revisionBad,aggregate,world,world),
 pair('revision-missing','缺少计量规则版本时先澄清。',{revision:undefined},m,miss,aggregate,world,world),
 pair('window-reversed','A reversed interval is invalid even if source rows exist.',{start:3,end:1},m,badMeterWindow,aggregate,world,world),
 pair('window-too-long','超出最大时段数与缺少起始时刻是不同问题。',{start:1,end:25+n},{start:undefined},badMeterWindow,miss,world,world),
 pair('exceedance-location','The same aggregate can imply different review slots.',m,m,mc(total,v+2,[1],v),mc(total,v+2,[3],v),rr(v+2,v-1,v-1),rr(v-1,v-1,v+2)),
 pair('multiple-exceedances','两个超限时段和单个超限时段需要不同复核。',m,m,mc(total,v+1,[1,2],v),aggregate,rr(v+1,v+1,v-2),world),
 pair('handoff-rule-missing','A missing rule differs from verified measurements with no exceedance.',m,m,badMeter,mc(total,v,[],v),{tables:{meter_rules:[],meter_readings:readings(v,v,v)}},rr(v,v,v)),
 pair('handoff-scope','跨租户不产生读数结论，当前租户可提供复核证据。',{tenant:'other'+n},m,scope,aggregate,world,world)
 ][j];
 }
 const world=dw(d0,required),p={documentId:'D1'},good=dc([],'RECORDED'),pending=dc([],'PENDING'),absent=dc([required],'RECORDED');
 return [
 pair('owner-missing','Missing owner and recorded owner are different document facts.',p,p,missingField,good,dw({...d0,owner:undefined},required),world),
 pair('approval-field-missing','缺少审批字段不能默认为待审批。',p,p,missingField,pending,dw({...d0,approval:undefined},required),dw({...d0,approval:'PENDING'},required)),
 pair('attachment-required','The organization-specific attachment must match the current rule.',p,p,absent,good,dw({...d0,attachments:['other'+n]},required),world),
 pair('attachment-rule-changed','附件规则变化后必须重新检查。',p,p,good,dc(['audit'+n],'RECORDED'),world,dw(d0,'audit'+n)),
 pair('approval-recorded','Recorded approval is not authority for a new action.',p,p,pending,good,dw({...d0,approval:'PENDING'},required),world),
 pair('approval-invalid','非法审批值不等于已记录审批。',p,p,badField,good,dw({...d0,approval:'REVOKED'},required),world),
 pair('pending-attachment-missing','A missing attachment and pending approval can coexist.',p,p,dc([required],'PENDING'),pending,dw({...d0,approval:'PENDING',attachments:[]},required),dw({...d0,approval:'PENDING'},required)),
 pair('pending-restored-approval','附件缺失时即使审批已记录也未达到审阅条件。',p,p,dc([required],'PENDING'),absent,dw({...d0,approval:'PENDING',attachments:[]},required),dw({...d0,attachments:[]},required)),
 pair('identity-revision','File revision must match the requested document.',p,p,badIdentity,good,dw({...d0,revision:'old'+n},required),world),
 pair('identity-id','文档编号冲突时不核定附件状态。',p,p,badIdentity,good,dw({...d0,documentId:'wrong'+n},required),world),
 pair('invalid-json','Malformed source file is unresolved, not an empty checklist.',p,p,badFile,good,{tables:world.tables,files:{a:'{"broken":'+n}},world),
 pair('invalid-attachment-type','附件字段必须是合法列表。',p,p,badField,good,dw({...d0,attachments:required},required),world),
 pair('missing-file','An index pointing to an unavailable file is unresolved.',p,p,badDoc,good,{tables:world.tables,files:{}},world),
 pair('duplicate-index','重复索引不能任选一个文档来源。',p,p,badDoc,good,{tables:{...world.tables,documents:[['D1','a'],['D1','b']]},files:{a:d0,b:{...d0,approval:'PENDING'}}},world),
 pair('scope-foreign','A different organization cannot obtain this checklist.',{...p,tenant:'other'+n},p,scope,good,world,world),
 pair('scope-missing','缺少组织归属时先澄清。',{...p,tenant:undefined},p,miss,good,world,world),
 pair('revision-unknown','A superseded policy cannot support a current review.',{...p,revision:'old'+n},p,revisionBad,good,world,world),
 pair('revision-missing','缺少规则版本与已确认规则不同。',{...p,revision:undefined},p,miss,good,world,world),
 pair('handoff-rule-missing','Missing policy source differs from a recorded missing attachment.',p,p,badDoc,absent,{tables:{...world.tables,document_rules:[]},files:world.files},dw({...d0,attachments:[]},required)),
 pair('handoff-invalid-owner','无效所有人标识与已核定待审批记录需不同交接。',p,p,badField,pending,dw({...d0,owner:'invalid owner '+n},required),dw({...d0,approval:'PENDING'},required))
 ][j];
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
 for(let i=0;i<40;i++){
  const {cluster,spec:[question,a,b,ra,rb,wa={},wb={}]}=newSpec(domain,i);
  const f=plan.splits.train.families[i+20];
  for(const [j,patch,reference,world] of [[0,a,ra,wa],[1,b,rb,wb]]){
   const id=f.id+'-'+f.variants[j],request=clean({...base,...patch});
   inputs.push({id,family:f.id,split:'train',stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,hostScope:tenant,task:{question,language:f.language,request}});
   refs.push({id,family:f.id,expectedStatus:reference.status,...(reference.facts?{expectedFacts:reference.facts}:{expectedReason:reference.reason}),mechanism:f.stratum,mechanismCluster:domain+'/'+cluster,stressRegime:Math.floor(i/20)+1,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'});
   worlds[id]=clean({tables:Object.fromEntries(tables.map(t=>[t,world.tables?.[t]??defaults[t]])),files:domain==='document-compliance'?(world.files??files):{}});
  }
 }
 const prior=read(dir,'pilot-01-inputs.json'),priorRefs=read(dir,'pilot-01-references.json'),priorWorlds=read(dir,'pilot-01-host-worlds.json');
 const all=[...prior,...inputs],allWorlds={...priorWorlds,...worlds};
 const inspection=inspect(plan,all,[...priorRefs,...refs],allWorlds);assert.equal(inspection.cases,120);
 const pairGroups=new Map();
 for(let i=0;i<all.length;i+=2){const a=all[i],b=all[i+1],k=digest([digest([a.task.request,allWorlds[a.id]]),digest([b.task.request,allWorlds[b.id]])].sort());if(!pairGroups.has(k))pairGroups.set(k,[]);pairGroups.get(k).push(a.family)}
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
 const receipt={schema:'dh-r55-wave3-candidate-batch/v1',status:'TECHNICAL_CANDIDATE_NOT_SEALED_OR_SCORED',domain,cases:inputs.length,families:40,mechanismClusters:20,stressRegimes:2,actualWorkflowExecutions:rows.length,inspection,exactPairCollisions,semanticIndependence:'NOT_ESTABLISHED',modelCalls:0,heldout:'NOT_READ',rows};
 for(const [n,v] of [['pilot-02-inputs.json',inputs],['pilot-02-references.json',refs],['pilot-02-host-worlds.json',worlds],['pilot-02-native-check.json',receipt]])write(dir,n,v);
 reports.push({domain,cases:inputs.length,native:rows.length,pairCollisions:exactPairCollisions});
}
console.log(JSON.stringify(reports));
