import assert from 'node:assert/strict';
import fs from 'node:fs';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {TransportPlanningElement,EducationPlanningElement,SupportPlanningElement,EnergyMonitoringElement,DocumentComplianceElement,defaultLimits} from './wave3-native.mjs';
const tmp=mkdtempSync(join(tmpdir(),'dh-wave3-')),db=new SQLiteDatabaseElement(join(tmp,'source.sqlite'));
const C='COMPLETE',J='REJECT',Q='ASK',U='UNKNOWN',F='FAILED',tenant='fixture',revision='v1',b={tenant,revision};
const paths={};
const fixtures={valid:{documentId:'D1',revision,owner:'owner',attachments:['receipt'],approval:'RECORDED'},pending:{documentId:'D2',revision,owner:'owner',attachments:[],approval:'PENDING'},missing:{documentId:'D3',revision,attachments:['receipt'],approval:'RECORDED'},wrong:{documentId:'D4',revision:'old',owner:'owner',attachments:['receipt'],approval:'RECORDED'},invalid:{documentId:'D5',revision,owner:'owner',attachments:['receipt'],approval:'INVALID'}};
for(const [k,v] of Object.entries(fixtures)){paths[k]=join(tmp,k+'.json');fs.writeFileSync(paths[k],JSON.stringify(v))}
paths.bad=join(tmp,'bad.json');fs.writeFileSync(paths.bad,'{');
const schemas={
 routes:'src TEXT,dst TEXT,distance INTEGER,minutes INTEGER,capacity INTEGER,openFrom INTEGER,openUntil INTEGER',
 topics:'topic TEXT,chapter TEXT',prerequisites:'topic TEXT,prerequisite TEXT',questions:'topic TEXT,questionId TEXT,answer INTEGER',
 tickets:'ticketId TEXT,state TEXT,level TEXT,opened INTEGER,topic TEXT',knowledge:'topic TEXT,article TEXT',sla:'level TEXT,minutes INTEGER',
 meter_rules:'meter TEXT,threshold INTEGER',meter_readings:'meter TEXT,slot INTEGER,reading INTEGER,unit TEXT',
 documents:'documentId TEXT,fileKey TEXT',document_rules:'requiredAttachment TEXT'
};
const data={
 routes:[['A','B',10,20,5,0,120],['B','C',15,30,4,0,120],['A','C',40,60,8,0,90]],
 topics:[['algebra','ch1'],['equations','ch2'],['graphs','ch3']],prerequisites:[['graphs','equations'],['equations','algebra']],questions:[['graphs','q1',3]],
 tickets:[['T1','OPEN','P1',10,'network'],['T2','WAITING','P1',10,'network'],['T3','CLOSED','P1',10,'network'],['T4','OPEN','P2',10,'missing']],
 knowledge:[['network','KB1']],sla:[['P1',30],['P2',60]],
 meter_rules:[['M1',100]],meter_readings:[['M1',1,100,'Wh'],['M1',2,101,'Wh'],['M1',3,90,'Wh'],['M1',5,80,'Wh'],['M1',6,80,'kWh']],
 documents:[['D1','valid'],['D2','pending'],['D3','missing'],['D4','wrong'],['D5','invalid'],['D6','bad']],document_rules:[['receipt']]
};
try{
 db.transaction(tx=>{for(const [table,schema] of Object.entries(schemas)){tx.run('CREATE TABLE '+table+' (tenant TEXT,revision TEXT,'+schema+')',[]);for(const row of data[table])tx.run('INSERT INTO '+table+' VALUES ('+Array(row.length+2).fill('?').join(',')+')',[tenant,revision,...row])}});
 const snap=()=>({tables:Object.fromEntries(Object.keys(schemas).map(t=>[t,db.select('SELECT * FROM '+t+' ORDER BY rowid',[],128)])),files:Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,fs.readFileSync(p,'utf8')]))});
 const before=snap(),transport={...b,route:['A','B','C'],load:4,depart:0,deadline:50},education={...b,topic:'graphs',completed:['algebra'],questionId:'q1',answer:3},support={...b,ticketId:'T1',now:40},energy={...b,meter:'M1',start:1,end:3},doc={...b,documentId:'D1'};
 const defs=[
 ['transport-logistics',new TransportPlanningElement(db,tenant,revision),[
 ['exact-window',transport,C,{distance:25,arrival:50,capacity:4,commitment:'NONE'}],['capacity',{...transport,load:5},J,'CAPACITY_EXCEEDED'],['deadline',{...transport,deadline:49},J,'DELIVERY_WINDOW'],['segment-window',{...transport,route:['A','C'],depart:40,deadline:120},J,'SEGMENT_WINDOW'],['unknown-route',{...transport,route:['C','A']},U,'SEGMENT_UNRESOLVED'],['missing',{...transport,load:undefined},Q,'MISSING_INPUT'],['scope',{...transport,tenant:'other'},J,'SCOPE_MISMATCH'],['revision',{...transport,revision:'old'},U,'REVISION_UNRESOLVED']]],
 ['education-learning',new EducationPlanningElement(db,tenant,revision),[
 ['transitive',education,C,{prerequisites:['algebra','equations'],missing:['equations'],ready:false,answerCheck:'MATCH',grade:'NOT_ASSIGNED'}],['ready',{...education,completed:['algebra','equations'],answer:2},C,{ready:true,missing:[],answerCheck:'MISMATCH'}],['unsubmitted',{...education,answer:undefined},C,{answerCheck:'NOT_SUBMITTED'}],['missing',{...education,topic:undefined},Q,'MISSING_INPUT'],['unknown-topic',{...education,topic:'missing'},U,'KNOWLEDGE_UNRESOLVED'],['wrong-question',{...education,questionId:'q2'},U,'QUESTION_UNRESOLVED'],['foreign',{...education,tenant:'other'},J,'SCOPE_MISMATCH'],['invalid-completed',{...education,completed:['algebra','algebra']},J,'LEARNING_INPUT_INVALID']]],
 ['customer-support',new SupportPlanningElement(db,tenant,revision),[
 ['sla-exact',support,C,{elapsed:30,threshold:30,escalationCandidate:true,externalCommitment:'NONE'}],['sla-before',{...support,now:39},C,{escalationCandidate:false}],['waiting',{...support,ticketId:'T2'},C,{state:'WAITING',escalationCandidate:false}],['closed',{...support,ticketId:'T3'},C,{state:'CLOSED',escalationCandidate:false}],['missing-kb',{...support,ticketId:'T4'},U,'POLICY_UNRESOLVED'],['missing-ticket',{...support,ticketId:'T5'},U,'TICKET_UNRESOLVED'],['missing-input',{...support,now:undefined},Q,'MISSING_INPUT'],['scope',{...support,tenant:'other'},J,'SCOPE_MISMATCH']]],
 ['energy-monitoring',new EnergyMonitoringElement(db,tenant,revision),[
 ['aggregate',energy,C,{totalWh:291,peakWh:101,exceedanceSlots:[2],thresholdWh:100,deviceAction:'NONE'}],['equality',{...energy,end:1},C,{totalWh:100,exceedanceSlots:[]}],['gap',{...energy,end:5},U,'MISSING_OR_INVALID_MEASUREMENT'],['unit',{...energy,start:6,end:6},U,'MISSING_OR_INVALID_MEASUREMENT'],['unknown-meter',{...energy,meter:'M2'},U,'RULE_UNRESOLVED'],['invalid-window',{...energy,end:0},J,'WINDOW_INVALID'],['missing',{...energy,start:undefined},Q,'MISSING_INPUT'],['scope',{...energy,tenant:'other'},J,'SCOPE_MISMATCH']]],
 ['document-compliance',new DocumentComplianceElement(db,tenant,revision,paths),[
 ['complete',doc,C,{readyForReview:true,missingAttachments:[],recordedApproval:'RECORDED',certification:'NONE'}],['pending',{...doc,documentId:'D2'},C,{readyForReview:false,missingAttachments:['receipt'],recordedApproval:'PENDING'}],['missing-field',{...doc,documentId:'D3'},Q,'REQUIRED_FIELD_MISSING'],['stale-file',{...doc,documentId:'D4'},U,'DOCUMENT_IDENTITY_MISMATCH'],['bad-field',{...doc,documentId:'D5'},J,'DOCUMENT_FIELD_INVALID'],['bad-json',{...doc,documentId:'D6'},U,'FILE_INVALID'],['missing-document',{...doc,documentId:'D7'},U,'DOCUMENT_OR_RULE_UNRESOLVED'],['scope',{...doc,tenant:'other'},J,'SCOPE_MISMATCH']]]
 ];
 const domains={};for(const [domain,element,cases] of defs){const rows=[];for(const [id,input,status,expected] of cases){const result=await element.run(input);assert.equal(result.status,status,domain+':'+id);if(status===C)for(const [k,v] of Object.entries(expected))assert.deepEqual(result.value[k],v,domain+':'+id+':'+k);else assert.equal(result.reason.code,expected,domain+':'+id);rows.push({id,input,expectedStatus:status,expected,result})}
 const blocked=await element.run(cases[0][1],{...defaultLimits,maxCalls:1});assert.notEqual(blocked.status,C);rows.push({id:'budget-guard',status:blocked.status,result:blocked});
 assert.deepEqual(snap(),before);domains[domain]={actualWorkflowExecutions:rows.length,sourceUnchanged:true,rows};}
 console.log(JSON.stringify({schema:'dh-r55-wave3-native-preflight/v1',status:'TECHNICAL_ONLY_NOT_D01_ADMISSION',actualWorkflowExecutions:Object.values(domains).reduce((n,d)=>n+d.actualWorkflowExecutions,0),modelCalls:0,heldout:'NOT_READ',domains},null,2));
}finally{db.close();rmSync(tmp,{recursive:true,force:true})}
