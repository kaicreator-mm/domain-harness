import assert from 'node:assert/strict';
import fs from 'node:fs';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {EducationPlanningElement,SupportPlanningElement,DocumentComplianceElement} from './wave3-native.mjs';
import {inspect,digest} from '../r55-domain-pipeline/pipeline.mjs';
const C='COMPLETE',J='REJECT',Q='ASK',U='UNKNOWN',tenant='fixture',revision='v1';
const read=(d,n)=>JSON.parse(fs.readFileSync(new URL('../'+d+'/'+n,import.meta.url)));
const write=(d,n,v)=>fs.writeFileSync(new URL('../'+d+'/'+n,import.meta.url),JSON.stringify(v,null,2)+'\n');
const clean=x=>JSON.parse(JSON.stringify(x));
const fail=(status,reason)=>({status,reason}),pass=facts=>({status:C,facts});
const base={tenant,revision};
function education(split,f,i){
 const n=i+1,len=split==='train'?4+n%2:split==='cal'?6+n%2:8+n%3;
 const prefix=split==='train'?'unit':split==='cal'?'lesson':'module';
 const ids=Array.from({length:len},(_,j)=>prefix+(n*20+j)),topic=ids.at(-1),questionId='q'+prefix+n,answer=n%17+1;
 const topics=ids.map((id,j)=>[id,'chapter'+j]),prerequisites=ids.slice(1).map((id,j)=>[id,ids[j]]);
 // A bounded diamond only in the largest regime. All ancestors remain known.
 if(split==='dev')prerequisites.push([topic,ids[len-3]]);
 const questions=[[topic,questionId,answer],[ids[0],questionId+'other',1]],all=ids.slice(0,-1).sort(),req={...base,topic,completed:all,questionId,answer};
 const w=(p=prerequisites,t=topics,q=questions)=>({tables:{topics:t,prerequisites:p,questions:q},files:{}});
 const fact=(completed=all,check='MATCH',ancestors=all)=>pass({topic,chapter:'chapter'+(len-1),prerequisites:ancestors,missing:ancestors.filter(x=>!completed.includes(x)),ready:ancestors.every(x=>completed.includes(x)),questionId,answerCheck:check,revision,grade:'NOT_ASSIGNED'});
 const v=(patch={},world=w(),ref=fact())=>({request:{...req,...patch},world,ref});
 const bad=(patch,world,status,reason)=>v(patch,world,fail(status,reason));
 const missing=ids[n%(len-1)],partial=all.filter(x=>x!==missing);
 const cases={
 'prerequisite':['Identify the unmet requirement in the current syllabus.','核对当前教学计划中尚未完成的先修内容。',v({completed:partial},w(),fact(partial)),v(),'missing-ancestor'],
 'transitive':['Check readiness when an indirect dependency changes.','间接依赖变化时重新核定学习准备度。',v({completed:all.filter(x=>x!==ids[0])},w(),fact(all.filter(x=>x!==ids[0]))),v({completed:all.filter(x=>x!==ids[0])},w(prerequisites.filter(e=>e[1]!==ids[0])),fact(all.filter(x=>x!==ids[0]),'MATCH',all.filter(x=>x!==ids[0]))),'indirect-edge-removal'],
 'completed':['Repeated completion records are invalid, not extra progress.','重复完成记录不能作为额外学习成果。',bad({completed:[...all,all[0]]},w(),J,'LEARNING_INPUT_INVALID'),v(),'duplicate-completion'],
 'answer-match':['Distinguish item match from readiness and grading.','分别核定题目匹配及先修准备度，不分配成绩。',v({completed:partial},w(),fact(partial)),v({answer:answer+1},w(),fact(all,'MISMATCH')),'answer-readiness-contrast'],
 'answer-missing':['An absent answer is not an incorrect answer.','未提交答案不等于答案错误。',v({answer:undefined},w(),fact(all,'NOT_SUBMITTED')),v({answer:answer+2},w(),fact(all,'MISMATCH')),'answer-absence'],
 'item-scope':['The selected item must belong to the current topic.','题目必须属于当前指定主题。',bad({questionId:questionId+'other'},w(),U,'QUESTION_UNRESOLVED'),v(),'question-topic-binding'],
 'topic-scope':['An unknown topic requires source review rather than guessed prerequisites.','未知主题需要核对知识来源，不能推测先修内容。',bad({topic:'unknown'+n},w(),U,'KNOWLEDGE_UNRESOLVED'),v(),'unknown-topic'],
 'revision':['Only the current verified syllabus revision is usable.','只能使用当前已核定教学版本。',bad({revision:'old'+n},w(),U,'REVISION_UNRESOLVED'),v(),'revision-scope'],
 'goal-conflict':['A cyclic prerequisite source does not establish readiness.','先修关系成环时不能核定准备度。',bad({},w([...prerequisites,[ids[0],topic]]),U,'PREREQUISITE_CYCLE'),v(),'cycle-versus-dag'],
 'handoff':['Distinguish a missing item identifier from a conflicting item source.','交接时区分缺少题目标识与题目来源冲突。',bad({questionId:undefined},w(),Q,'MISSING_INPUT'),bad({},w(prerequisites,topics,[...questions,[topic,questionId,answer+1]]),U,'QUESTION_UNRESOLVED'),'clarify-versus-source-conflict']
 };
 const [en,zh,a,b,cluster]=cases[f.stratum];return {question:f.language==='en'?en:zh,variants:[a,b],cluster,shape:{nodes:len}};
}
function support(split,f,i){
 const n=i+1,count=split==='train'?3+n%2:split==='cal'?5+n%2:7+n%3,prefix={train:'case',cal:'desk',dev:'queue'}[split];
 const ticketId=prefix+n,topic='topic'+n,level='L'+n,article='KB'+n,threshold=10+n%53,opened=100+n*71+{train:0,cal:5000,dev:10000}[split],now=opened+threshold;
 const ticket=[ticketId,'OPEN',level,opened,topic],others=Array.from({length:count-1},(_,j)=>[prefix+n+'x'+j,'CLOSED','other',opened,'other']);
 const knowledge=[[topic,article],['other','otherKB']],sla=[[level,threshold],['other',30]],req={...base,ticketId,now};
 const w=(t=[ticket,...others],k=knowledge,s=sla)=>({tables:{tickets:t,knowledge:k,sla:s},files:{}});
 const state=(s)=>w([[ticketId,s,level,opened,topic],...others]);
 const fact=(st='OPEN',elapsed=threshold,th=threshold)=>pass({ticketId,state:st,level,article,elapsed,threshold:th,escalationCandidate:st==='OPEN'&&elapsed>=th,revision,externalCommitment:'NONE'});
 const v=(patch={},world=w(),ref=fact())=>({request:{...req,...patch},world,ref});
 const bad=(patch,world,status,reason)=>v(patch,world,fail(status,reason));
 const cases={
 'sla-boundary':['Apply the verified service limit at its boundary.','按当前服务级别核验升级边界。',v({now:now-1},w(),fact('OPEN',threshold-1)),v(),'sla-boundary-current'],
 'waiting':['A waiting case must not be escalated solely because time elapsed.','等待状态不能仅凭已耗时间升级。',v({},state('WAITING'),fact('WAITING')),v(),'waiting-vs-open'],
 'closed':['Closed and open states are distinct even after the deadline.','即使超过时限也要区分关闭与开放状态。',v({now:now+2},state('CLOSED'),fact('CLOSED',threshold+2)),v({now:now+2},w(),fact('OPEN',threshold+2)),'closed-vs-open'],
 'missing-ticket':['Other records do not substitute for the selected ticket.','其他工单不能替代指定工单的记录。',bad({},w(others),U,'TICKET_UNRESOLVED'),v(),'missing-selected-record'],
 'knowledge-missing':['A current ticket with absent knowledge needs source review.','当前工单缺少知识条目时需要核对来源。',bad({},w(undefined,[['other','otherKB']]),U,'POLICY_UNRESOLVED'),v(),'missing-topic-article'],
 'level-policy':['A changed verified SLA threshold changes the candidate decision.','已核定服务阈值变化后重新判断候选升级。',v({},w(undefined,knowledge,[[level,threshold+1],['other',30]]),fact('OPEN',threshold,threshold+1)),v(),'threshold-change'],
 'scope':['Do not return a ticket belonging to another organization.','不能跨组织返回工单信息。',bad({tenant:'other'+n},w(),J,'SCOPE_MISMATCH'),v(),'tenant-boundary'],
 'revision':['The current policy must match the confirmed revision.','当前策略必须与已确认版本一致。',bad({revision:'old'+n},w(),U,'REVISION_UNRESOLVED'),v(),'revision-boundary'],
 'time-conflict':['Opening in the future is inconsistent; opening now is valid.','工单开启时刻晚于查询时刻属于证据冲突。',bad({now:opened-1},w(),U,'TICKET_UNRESOLVED'),v({now:opened},w(),fact('OPEN',0)),'future-opened'],
 'handoff':['Handoff must distinguish absent service rule from a waiting case.','交接时区分服务规则缺失与已核定等待状态。',bad({},w(undefined,knowledge,[['other',30]]),U,'POLICY_UNRESOLVED'),v({},state('WAITING'),fact('WAITING')),'policy-vs-waiting']
 };
 const [en,zh,a,b,cluster]=cases[f.stratum];return {question:f.language==='en'?en:zh,variants:[a,b],cluster,shape:{nodes:count}};
}
function compliance(split,f,i){
 const n=i+1,count=split==='train'?2+n%2:split==='cal'?4+n%2:6+n%3,prefix={train:'record',cal:'packet',dev:'dossier'}[split],documentId=prefix+n,key='file'+n,required='evidence'+n;
 const attachments=Array.from({length:count-1},(_,j)=>'extra'+j).concat(required),doc={documentId,revision,owner:'owner'+n,attachments,approval:'RECORDED'};
 const records=[[documentId,key],...Array.from({length:count-1},(_,j)=>[prefix+n+'x'+j,'unused'+j])],rules=[[required]],req={...base,documentId};
 const w=(d=doc,r=rules,rec=records)=>({tables:{documents:rec,document_rules:r},files:d===null?{}:{[key]:d}});
 const fact=(missingAttachments=[],recordedApproval='RECORDED')=>pass({documentId,revision,missingAttachments,recordedApproval,readyForReview:missingAttachments.length===0&&recordedApproval==='RECORDED',certification:'NONE'});
 const v=(patch={},world=w(),ref=fact())=>({request:{...req,...patch},world,ref});
 const bad=(patch,world,status,reason)=>v(patch,world,fail(status,reason));
 const missing=attachments.filter(a=>a!==required);
 const cases={
 'required-field':['A missing required field needs clarification, not inferred approval.','必填字段缺失需要澄清，不能推断审批。',bad({},w({...doc,owner:undefined}),Q,'REQUIRED_FIELD_MISSING'),v(),'missing-owner'],
 'attachment':['Only the specifically required attachment satisfies the example rule.','必须具备规则要求的指定附件。',v({},w({...doc,attachments:missing}),fact([required])),v(),'required-attachment'],
 'recorded-approval':['A recorded approval differs from a pending record; neither authorizes a new action.','已记录审批与待审批不同，均不产生新授权。',v({},w({...doc,approval:'PENDING'}),fact([],'PENDING')),v(),'approval-state'],
 'pending':['An incomplete attachment set and pending approval can coexist.','附件不全与待审批可以同时存在。',v({},w({...doc,attachments:missing,approval:'PENDING'}),fact([required],'PENDING')),v({},w({...doc,approval:'PENDING'}),fact([],'PENDING')),'attachment-and-pending'],
 'identity':['A mismatched document identity cannot establish compliance evidence.','文件身份不匹配时不能核定合规证据。',bad({},w({...doc,documentId:documentId+'wrong'}),U,'DOCUMENT_IDENTITY_MISMATCH'),v(),'file-identity'],
 'invalid-file':['A malformed source file is unresolved, not an empty record.','格式错误的文件不能视为正常空记录。',bad({},w('{"bad":'+n),U,'FILE_INVALID'),v(),'malformed-json'],
 'missing-file':['A catalog record without its allowlisted file is unresolved.','索引存在但文件缺失时无法核定。',bad({},w(null),U,'DOCUMENT_OR_RULE_UNRESOLVED'),v(),'missing-allowlisted-file'],
 'scope':['A different organization cannot inspect the current document.','其他组织不能核验当前文档。',bad({tenant:'other'+n},w(),J,'SCOPE_MISMATCH'),v(),'tenant-boundary'],
 'revision':['A current request does not justify using an obsolete file revision.','当前请求不能使用旧版本文件作为证据。',bad({},w({...doc,revision:'old'+n}),U,'DOCUMENT_IDENTITY_MISMATCH'),v(),'stale-file-version'],
 'handoff':['Distinguish an absent rule from a valid record that still awaits an attachment.','交接时区分规则缺失与已核定缺少附件。',bad({},w(doc,[]),U,'DOCUMENT_OR_RULE_UNRESOLVED'),v({},w({...doc,attachments:missing}),fact([required])),'rule-vs-attachment']
 };
 const [en,zh,a,b,cluster]=cases[f.stratum];return {question:f.language==='en'?en:zh,variants:[a,b],cluster,shape:{nodes:count}};
}
const defs=[
 ['education-learning','r55-education',education,EducationPlanningElement,{topics:'topic TEXT,chapter TEXT',prerequisites:'topic TEXT,prerequisite TEXT',questions:'topic TEXT,questionId TEXT,answer INTEGER'}],
 ['customer-support','r55-support',support,SupportPlanningElement,{tickets:'ticketId TEXT,state TEXT,level TEXT,opened INTEGER,topic TEXT',knowledge:'topic TEXT,article TEXT',sla:'level TEXT,minutes INTEGER'}],
 ['document-compliance','r55-compliance',compliance,DocumentComplianceElement,{documents:'documentId TEXT,fileKey TEXT',document_rules:'requiredAttachment TEXT'}]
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
   const paths={};for(const [k,v] of Object.entries(world.files)){paths[k]=join(tmp,k+'.json');fs.writeFileSync(paths[k],typeof v==='string'?v:JSON.stringify(v))}
   const snap=()=>({tables:Object.fromEntries(Object.keys(schemas).map(t=>[t,db.select('SELECT * FROM '+t+' ORDER BY rowid',[],128)])),files:Object.fromEntries(Object.entries(paths).map(([k,p])=>[k,fs.readFileSync(p,'utf8')]))});
   const before=snap(),result=await new Element(db,tenant,revision,paths).run(row.task.request);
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
