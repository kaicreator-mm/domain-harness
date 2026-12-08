import {runRecognitionHandling, GraphQueryElement, JsonReader} from '@kaicreator/domain-harness';
import {readFileSync} from 'node:fs';
export const ok=value=>({status:'COMPLETE',value});
export const stop=(status,code)=>({status,reason:{code,message:code}});
const ask=code=>stop('ASK',code),reject=code=>stop('REJECT',code),unknown=code=>stop('UNKNOWN',code);
const id=x=>typeof x==='string'&&/^[a-zA-Z0-9_-]{1,40}$/.test(x);
const integer=(x,min=0,max=1000000)=>Number.isSafeInteger(x)&&x>=min&&x<=max;
const base=(x,required)=>!x||typeof x!=='object'||required.some(k=>x[k]===undefined)?ask('MISSING_INPUT'):null;
const validRevision=(x,revision)=>x.revision===revision;
const bounded=(db,sql,args)=>db.select(sql,args,33);
const unique=rows=>rows.length===1?rows[0]:null;
export const defaultLimits={maxCalls:2,maxSteps:5,maxDepth:1};
// Each adapter receives only a host-selected fixture scope and a read-only path.
export class TransportPlanningElement{
 constructor(db,tenant,revision){this.db=db;this.tenant=tenant;this.revision=revision}
 run(x,limits=defaultLimits){return runRecognitionHandling(limits,()=>{
  const missing=base(x,['tenant','revision','route','load','depart','deadline']);if(missing)return missing;
  if(x.tenant!==this.tenant)return reject('SCOPE_MISMATCH');
  if(!validRevision(x,this.revision))return unknown('REVISION_UNRESOLVED');
  if(!Array.isArray(x.route)||x.route.length<2||x.route.length>6||!x.route.every(id)||new Set(x.route).size!==x.route.length||!integer(x.load,1)||!integer(x.depart)||!integer(x.deadline)||x.depart>x.deadline)return reject('ROUTE_INPUT_INVALID');
  return ok(structuredClone(x));
 },v=>{
  const segments=[];
  for(let i=0;i<v.route.length-1;i++){
   const rows=bounded(this.db,'SELECT src,dst,distance,minutes,capacity,openFrom,openUntil FROM routes WHERE tenant=? AND revision=? AND src=? AND dst=?',[this.tenant,this.revision,v.route[i],v.route[i+1]]);
   const e=unique(rows);if(!e||!['distance','minutes','capacity','openFrom','openUntil'].every(k=>integer(e[k]))||e.minutes<1||e.openFrom>e.openUntil)return unknown('SEGMENT_UNRESOLVED');
   segments.push(e);
  }
  let time=v.depart,distance=0;
  for(const e of segments){if(v.load>e.capacity)return reject('CAPACITY_EXCEEDED');if(time<e.openFrom||time+e.minutes>e.openUntil)return reject('SEGMENT_WINDOW');time+=e.minutes;distance+=e.distance}
  if(time>v.deadline)return reject('DELIVERY_WINDOW');
  return ok({route:v.route,distance,arrival:time,capacity:Math.min(...segments.map(e=>e.capacity)),revision:this.revision,commitment:'NONE'});
 });}
}
export class EducationPlanningElement{
 constructor(db,tenant,revision){this.db=db;this.tenant=tenant;this.revision=revision}
 run(x,limits=defaultLimits){return runRecognitionHandling(limits,()=>{
  const missing=base(x,['tenant','revision','topic','completed','questionId']);if(missing)return missing;
  if(x.tenant!==this.tenant)return reject('SCOPE_MISMATCH');
  if(!validRevision(x,this.revision))return unknown('REVISION_UNRESOLVED');
  if(!id(x.topic)||!id(x.questionId)||!Array.isArray(x.completed)||x.completed.length>16||!x.completed.every(id)||new Set(x.completed).size!==x.completed.length)return reject('LEARNING_INPUT_INVALID');
  return ok(structuredClone(x));
 },v=>{
  const topics=bounded(this.db,'SELECT topic,chapter FROM topics WHERE tenant=? AND revision=?',[this.tenant,this.revision]);
  const edges=bounded(this.db,'SELECT topic AS "from",prerequisite AS "to" FROM prerequisites WHERE tenant=? AND revision=?',[this.tenant,this.revision]);
  if(topics.length>32||edges.length>32)return unknown('KNOWLEDGE_LIMIT');
  const known=new Set(topics.map(t=>t.topic));if(known.size!==topics.length||!known.has(v.topic)||v.completed.some(t=>!known.has(t))||edges.some(e=>!known.has(e.from)||!known.has(e.to)))return unknown('KNOWLEDGE_UNRESOLVED');
  // Reject cyclic source graph before computing bounded prerequisite reachability.
  const visiting=new Set(),visited=new Set();
  function visit(t){if(visiting.has(t))return false;if(visited.has(t))return true;visiting.add(t);for(const e of edges.filter(e=>e.from===t))if(!visit(e.to))return false;visiting.delete(t);visited.add(t);return true}
  if(![...known].every(visit))return unknown('PREREQUISITE_CYCLE');
  const graph=new GraphQueryElement().search(edges.map(e=>({...e,type:'requires'})),{start:v.topic,direction:'OUT',relationTypes:['requires'],limits:{maxDepth:16,maxVisited:128,maxReturned:64}});
  if(!graph.complete)return unknown('PREREQUISITE_INCOMPLETE');
  const prereqs=[...new Set(graph.paths.map(p=>p.nodes.at(-1)))].sort(),missing=prereqs.filter(t=>!v.completed.includes(t));
  const q=unique(bounded(this.db,'SELECT topic,questionId,answer FROM questions WHERE tenant=? AND revision=? AND questionId=?',[this.tenant,this.revision,v.questionId]));
  if(!q||q.topic!==v.topic||!integer(q.answer))return unknown('QUESTION_UNRESOLVED');
  if(v.answer!==undefined&&!integer(v.answer))return reject('ANSWER_INVALID');
  return ok({topic:v.topic,chapter:topics.find(t=>t.topic===v.topic).chapter,prerequisites:prereqs,missing,ready:missing.length===0,questionId:v.questionId,answerCheck:v.answer===undefined?'NOT_SUBMITTED':v.answer===q.answer?'MATCH':'MISMATCH',revision:this.revision,grade:'NOT_ASSIGNED'});
 });}
}
export class SupportPlanningElement{
 constructor(db,tenant,revision){this.db=db;this.tenant=tenant;this.revision=revision}
 run(x,limits=defaultLimits){return runRecognitionHandling(limits,()=>{
  const missing=base(x,['tenant','revision','ticketId','now']);if(missing)return missing;
  if(x.tenant!==this.tenant)return reject('SCOPE_MISMATCH');if(!validRevision(x,this.revision))return unknown('REVISION_UNRESOLVED');
  if(!id(x.ticketId)||!integer(x.now))return reject('TICKET_INPUT_INVALID');return ok(structuredClone(x));
 },v=>{
  const t=unique(bounded(this.db,'SELECT ticketId,state,level,opened,topic FROM tickets WHERE tenant=? AND revision=? AND ticketId=?',[this.tenant,this.revision,v.ticketId]));
  if(!t||!['OPEN','WAITING','CLOSED'].includes(t.state)||!integer(t.opened)||t.opened>v.now)return unknown('TICKET_UNRESOLVED');
  const k=unique(bounded(this.db,'SELECT topic,article FROM knowledge WHERE tenant=? AND revision=? AND topic=?',[this.tenant,this.revision,t.topic]));
  const sla=unique(bounded(this.db,'SELECT level,minutes FROM sla WHERE tenant=? AND revision=? AND level=?',[this.tenant,this.revision,t.level]));
  if(!k||!id(k.article)||!sla||!integer(sla.minutes,1))return unknown('POLICY_UNRESOLVED');
  const elapsed=v.now-t.opened;
  return ok({ticketId:t.ticketId,state:t.state,level:t.level,article:k.article,elapsed,threshold:sla.minutes,escalationCandidate:t.state==='OPEN'&&elapsed>=sla.minutes,revision:this.revision,externalCommitment:'NONE'});
 });}
}
export class EnergyMonitoringElement{
 constructor(db,tenant,revision){this.db=db;this.tenant=tenant;this.revision=revision}
 run(x,limits=defaultLimits){return runRecognitionHandling(limits,()=>{
  const missing=base(x,['tenant','revision','meter','start','end']);if(missing)return missing;
  if(x.tenant!==this.tenant)return reject('SCOPE_MISMATCH');if(!validRevision(x,this.revision))return unknown('REVISION_UNRESOLVED');
  if(!id(x.meter)||!integer(x.start)||!integer(x.end)||x.end<x.start||x.end-x.start>=24)return reject('WINDOW_INVALID');return ok(structuredClone(x));
 },v=>{
  const p=unique(bounded(this.db,'SELECT threshold FROM meter_rules WHERE tenant=? AND revision=? AND meter=?',[this.tenant,this.revision,v.meter]));
  if(!p||!integer(p.threshold))return unknown('RULE_UNRESOLVED');
  const rows=bounded(this.db,'SELECT slot,reading,unit FROM meter_readings WHERE tenant=? AND revision=? AND meter=? AND slot>=? AND slot<=? ORDER BY slot',[this.tenant,this.revision,v.meter,v.start,v.end]);
  const expected=v.end-v.start+1;
  if(rows.length!==expected||rows.some((r,i)=>r.slot!==v.start+i||!integer(r.reading)||r.unit!=='Wh'))return unknown('MISSING_OR_INVALID_MEASUREMENT');
  const values=rows.map(r=>r.reading);
  return ok({meter:v.meter,start:v.start,end:v.end,totalWh:values.reduce((n,x)=>n+x,0),peakWh:Math.max(...values),exceedanceSlots:rows.filter(r=>r.reading>p.threshold).map(r=>r.slot),thresholdWh:p.threshold,revision:this.revision,deviceAction:'NONE'});
 });}
}
export class DocumentComplianceElement{
 constructor(db,tenant,revision,fixtureFiles){this.db=db;this.tenant=tenant;this.revision=revision;this.files=Object.freeze({...fixtureFiles})}
 run(x,limits=defaultLimits){return runRecognitionHandling(limits,()=>{
  const missing=base(x,['tenant','revision','documentId']);if(missing)return missing;
  if(x.tenant!==this.tenant)return reject('SCOPE_MISMATCH');if(!validRevision(x,this.revision))return unknown('REVISION_UNRESOLVED');
  if(!id(x.documentId))return reject('DOCUMENT_INPUT_INVALID');return ok(structuredClone(x));
 },v=>{
  const record=unique(bounded(this.db,'SELECT documentId,fileKey FROM documents WHERE tenant=? AND revision=? AND documentId=?',[this.tenant,this.revision,v.documentId]));
  const rule=unique(bounded(this.db,'SELECT requiredAttachment FROM document_rules WHERE tenant=? AND revision=?',[this.tenant,this.revision]));
  if(!record||!rule||!id(rule.requiredAttachment)||!Object.hasOwn(this.files,record.fileKey))return unknown('DOCUMENT_OR_RULE_UNRESOLVED');
  let parsed;try{parsed=new JsonReader().read(readFileSync(this.files[record.fileKey],'utf8'))}catch{return unknown('FILE_UNAVAILABLE')}
  if(parsed.kind!=='SUCCEEDED'||!parsed.value||typeof parsed.value!=='object'||Array.isArray(parsed.value))return unknown('FILE_INVALID');
  const d=parsed.value;if(d.documentId!==v.documentId||d.revision!==this.revision)return unknown('DOCUMENT_IDENTITY_MISMATCH');
  if(d.owner===undefined||d.attachments===undefined||d.approval===undefined)return ask('REQUIRED_FIELD_MISSING');
  if(!id(d.owner)||!Array.isArray(d.attachments)||!d.attachments.every(id)||!['RECORDED','PENDING'].includes(d.approval))return reject('DOCUMENT_FIELD_INVALID');
  const missing=d.attachments.includes(rule.requiredAttachment)?[]:[rule.requiredAttachment];
  return ok({documentId:v.documentId,revision:this.revision,missingAttachments:missing,recordedApproval:d.approval,readyForReview:missing.length===0&&d.approval==='RECORDED',certification:'NONE'});
 });}
}
