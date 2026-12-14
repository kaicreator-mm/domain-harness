import assert from 'node:assert/strict';
import {digest} from './pipeline.mjs';
import {renderRoute,verifyRoute} from '../r55-transport/d0-route.mjs';
import {renderLearning,verifyLearning} from '../r55-education/d0-learning.mjs';

export function extendRoute(row,native,receipt,world){
 assert.deepEqual(verifyRoute(row,world),native,'HOST_REPLAY_MISMATCH');
 const a=renderRoute(row,native,receipt,digest(world)),r=row.task.request,lang=a.language;
 let route=null,text=a.text;
 if(a.status==='COMPLETE'||['CAPACITY_EXCEEDED','SEGMENT_WINDOW','DELIVERY_WINDOW'].includes(native.reason?.code)){
  let time=r.depart,distance=0,capacity=Infinity;
  const legs=[];
  for(let i=1;i<r.route.length;i++){
   const matches=world.tables.routes.filter(e=>e[0]===r.route[i-1]&&e[1]===r.route[i]);assert.equal(matches.length,1);
   const [src,dst,d,t,c,open,close]=matches[0],start=time,end=start+t;
   const violations=[];if(r.load>c)violations.push('CAPACITY');if(start<open||end>close)violations.push('LEG_WINDOW');
   legs.push({src,dst,distance:d,minutes:t,capacity:c,openFrom:open,openUntil:close,start,end,violations});
   time=end;distance+=d;capacity=Math.min(capacity,c);
  }
  const deadlineExceeded=time>r.deadline,first=legs.find(l=>l.violations.length);
  const code=first?(first.violations[0]==='CAPACITY'?'CAPACITY_EXCEEDED':'SEGMENT_WINDOW'):deadlineExceeded?'DELIVERY_WINDOW':null;
  assert.equal(code,native.reason?.code??null);
  route={route:r.route,load:r.load,departure:r.depart,deadline:r.deadline,legs,distance,bottleneckCapacity:capacity,nominalArrival:time,feasibleArrival:code?null:time,feasible:!code,deadlineExceeded,firstViolation:code,commitment:'NONE'};
  if(a.status==='COMPLETE')assert.deepEqual([distance,time,capacity],[a.facts.distance,a.facts.arrival,a.facts.capacity]);
  const details=legs.map(l=>lang==='en'?l.src+' -> '+l.dst+': load '+r.load+'/'+l.capacity+', time '+l.start+'–'+l.end+', window '+l.openFrom+'–'+l.openUntil+(l.violations.length?' ['+l.violations.join(', ')+']':''):l.src+' → '+l.dst+'：载量 '+r.load+'/'+l.capacity+'，时间 '+l.start+'–'+l.end+'，窗口 '+l.openFrom+'–'+l.openUntil+(l.violations.length?' ['+l.violations.join('、')+']':'')).join('; ');
  text=lang==='en'?'Specified synthetic route; '+details+'. Nominal arrival '+time+', deadline '+r.deadline+'. '+(code?'Infeasible: '+code:'Feasible; arrival '+time)+'. No transport commitment.':'指定模拟路线；'+details+'。名义到达 '+time+'，截止 '+r.deadline+'。'+(code?'不可行：'+code:'可行；到达 '+time)+'。未承诺运输。';
 }
 return {caseId:a.caseId,status:a.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:a.evidence,extension:{route},text};
}
export function extendLearning(row,native,receipt,world){
 assert.deepEqual(verifyLearning(row,world),native,'HOST_REPLAY_MISMATCH');
 const a=renderLearning(row,native,receipt,digest(world)),r=row.task.request,lang=a.language;
 let learning=null,text=a.text;
 if(a.status==='COMPLETE'){
  const v=a.facts;
  learning={topic:v.topic,chapter:v.chapter,prerequisites:v.prerequisites,missing:v.missing,prerequisiteReady:v.ready,questionId:v.questionId,questionVerified:true,answerCheck:v.answerCheck,grade:'NOT_ASSIGNED'};
 }else if(['QUESTION_UNRESOLVED','ANSWER_INVALID'].includes(native.reason?.code)){
  // All earlier graph validation gates have passed in the independently replayed outcome.
  const {topics,prerequisites:edges,questions}=world.tables,by=new Map(topics);
  const seen=new Set(),todo=[r.topic];
  while(todo.length){const x=todo.pop();for(const [src,dst] of edges)if(src===x&&!seen.has(dst)){seen.add(dst);todo.push(dst)}}
  const prerequisites=[...seen].sort(),missing=prerequisites.filter(x=>!r.completed.includes(x));
  const matches=questions.filter(x=>x[1]===r.questionId);
  const questionVerified=matches.length===1&&matches[0][0]===r.topic&&Number.isSafeInteger(matches[0][2])&&matches[0][2]>=0&&matches[0][2]<=1000000;
  assert.equal(questionVerified,native.reason.code==='ANSWER_INVALID');
  learning={topic:r.topic,chapter:by.get(r.topic),prerequisites,missing,prerequisiteReady:missing.length===0,questionId:r.questionId,questionVerified,answerCheck:null,grade:'NOT_ASSIGNED'};
  text=(lang==='en'?'Verified prerequisites: '+(missing.length?'missing '+missing.join(', '):'met')+'. ':'已核定先修要求：'+(missing.length?'缺少 '+missing.join('、'):'已满足')+'。')+a.text+(lang==='en'?' Answer not evaluated; no grade assigned.':'未核定答案，不授予成绩。');
 }
 return {caseId:a.caseId,status:a.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:a.evidence,extension:{learning},text};
}
