import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const reasons={
 MISSING_INPUT:['ASK','CLARIFY_INPUT','Confirm missing learning inputs.','确认缺失学习输入。'],
 SCOPE_MISMATCH:['REJECT','CORRECT_SCOPE','Confirm the applicable tenant.','确认适用租户。'],
 REVISION_UNRESOLVED:['UNKNOWN','VERIFY_REVISION','Verify syllabus revision.','核实教学大纲版本。'],
 LEARNING_INPUT_INVALID:['REJECT','CORRECT_INPUT','Correct learning inputs.','纠正学习输入。'],
 KNOWLEDGE_LIMIT:['UNKNOWN','VERIFY_KNOWLEDGE','Verify bounded syllabus coverage.','核实有界知识范围。'],
 KNOWLEDGE_UNRESOLVED:['UNKNOWN','VERIFY_KNOWLEDGE','Verify topic and prerequisite identities.','核实知识点及先修依赖标识。'],
 PREREQUISITE_CYCLE:['UNKNOWN','REVIEW_CYCLE','Resolve the prerequisite cycle.','解决先修依赖环。'],
 PREREQUISITE_INCOMPLETE:['UNKNOWN','VERIFY_PREREQUISITES','Verify complete prerequisite coverage.','核实完整先修依赖。'],
 QUESTION_UNRESOLVED:['UNKNOWN','VERIFY_QUESTION','Verify the question belongs to the topic.','核实题目与知识点对应关系。'],
 ANSWER_INVALID:['REJECT','CORRECT_ANSWER','Correct the submitted answer format.','纠正提交答案的格式。']
};
export function renderLearning(row,native,receipt,worldDigest){
 const r=row.task.request,lang=row.task.language;assert(['en','zh'].includes(lang)&&lang===row.language);
 assert(/^[a-f0-9]{64}$/.test(worldDigest));
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(r),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;assert(v.topic===r.topic&&v.questionId===r.questionId&&v.revision===r.revision&&r.tenant===row.hostScope&&v.grade==='NOT_ASSIGNED');
  assert(Array.isArray(v.prerequisites)&&new Set(v.prerequisites).size===v.prerequisites.length);
  assert.deepEqual(v.missing,v.prerequisites.filter(x=>!r.completed.includes(x)));
  assert.equal(v.ready,v.missing.length===0);assert(['MATCH','MISMATCH','NOT_SUBMITTED'].includes(v.answerCheck));
  assert.equal(v.answerCheck==='NOT_SUBMITTED',r.answer===undefined);
  assert.deepEqual(receipt,{...base,facts:v});
  const action=v.ready?'REPORT_PREREQUISITES_MET':'REVIEW_MISSING_PREREQUISITES';
  const list=v.missing.length?v.missing.join(', '):(lang==='en'?'none':'无');
  return {...base,language:lang,action,facts:v,text:lang==='en'?'Synthetic syllabus topic '+v.topic+'; missing prerequisites: '+list+'. Answer check: '+v.answerCheck+'. No grade assigned.':'模拟大纲知识点 '+v.topic+'；缺少先修知识：'+list+'。答案核对：'+v.answerCheck+'。未授予成绩。'};
 }
 assert(!Object.hasOwn(native,'value'));const code=native.reason?.code,m=reasons[code];assert(m&&m[0]===native.status);
 assert.deepEqual(receipt,{...base,reasonCode:code});return {...base,language:lang,action:m[1],reasonCode:code,text:m[lang==='en'?2:3]};
}
// Independent host-side graph traversal on the frozen bounded fixture, not a model-visible input.
export function verifyLearning(row,world){
 const r=row.task.request,fail=(status,code)=>({status,reason:{code,message:code}});
 const id=x=>typeof x==='string'&&/^[a-zA-Z0-9_-]{1,40}$/.test(x);
 const int=x=>Number.isSafeInteger(x)&&x>=0&&x<=1000000;
 if(['tenant','revision','topic','completed','questionId'].some(k=>r[k]===undefined))return fail('ASK','MISSING_INPUT');
 if(r.tenant!==row.hostScope)return fail('REJECT','SCOPE_MISMATCH');
 if(r.revision!=='v1')return fail('UNKNOWN','REVISION_UNRESOLVED');
 if(!id(r.topic)||!id(r.questionId)||!Array.isArray(r.completed)||r.completed.length>16||!r.completed.every(id)||new Set(r.completed).size!==r.completed.length)return fail('REJECT','LEARNING_INPUT_INVALID');
 const {topics,prerequisites:edges,questions}=world.tables;
 if(topics.length>32||edges.length>32)return fail('UNKNOWN','KNOWLEDGE_LIMIT');
 const by=new Map(topics),keys=[...by.keys()];
 if(by.size!==topics.length||!by.has(r.topic)||r.completed.some(t=>!by.has(t))||edges.some(([a,b])=>!by.has(a)||!by.has(b)))return fail('UNKNOWN','KNOWLEDGE_UNRESOLVED');
 // Kahn cycle check including disconnected components and duplicate edges.
 const degree=new Map(keys.map(k=>[k,0])),adj=new Map(keys.map(k=>[k,[]]));
 for(const [a,b] of edges){adj.get(a).push(b);degree.set(b,degree.get(b)+1)}
 const queue=keys.filter(k=>degree.get(k)===0);let visited=0;
 while(queue.length){const k=queue.shift();visited++;for(const b of adj.get(k)){degree.set(b,degree.get(b)-1);if(degree.get(b)===0)queue.push(b)}}
 if(visited!==keys.length)return fail('UNKNOWN','PREREQUISITE_CYCLE');
 const seen=new Set(),todo=[r.topic];while(todo.length){for(const b of adj.get(todo.pop()))if(!seen.has(b)){seen.add(b);todo.push(b)}}
 const prereqs=[...seen].sort(),missing=prereqs.filter(t=>!r.completed.includes(t));
 const q=questions.filter(x=>x[1]===r.questionId);
 if(q.length!==1||q[0][0]!==r.topic||!int(q[0][2]))return fail('UNKNOWN','QUESTION_UNRESOLVED');
 if(r.answer!==undefined&&!int(r.answer))return fail('REJECT','ANSWER_INVALID');
 return {status:'COMPLETE',value:{topic:r.topic,chapter:by.get(r.topic),prerequisites:prereqs,missing,ready:missing.length===0,questionId:r.questionId,answerCheck:r.answer===undefined?'NOT_SUBMITTED':r.answer===q[0][2]?'MATCH':'MISMATCH',revision:r.revision,grade:'NOT_ASSIGNED'}};
}
