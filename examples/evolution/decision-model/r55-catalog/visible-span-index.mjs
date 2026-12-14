// Source annotation interface only. Never infer semantic truth from binding.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const sha=s=>createHash('sha256').update(s,'utf8').digest('hex');
export function indexQuestion(question){
 assert(typeof question==='string'&&question.length>0&&question.length<=8192);
 const spans=[];let start=0,cp=0;
 // Preserve delimiters and all whitespace; avoid splitting decimal points.
 const append=end=>{
  if(end===start)return;
  const text=question.slice(start,end),n=[...text].length;
  spans.push({id:'S'+String(spans.length+1).padStart(2,'0'),text,startUTF16:start,endUTF16:end,startCodePoint:cp,endCodePoint:cp+n});
  start=end;cp+=n;
 };
 for(const m of question.matchAll(/[。！？；;!?]+|\.(?=\s|$)/gu))append(m.index+m[0].length);
 append(question.length);
 assert(spans.length<=64);
 assert.equal(spans.map(x=>x.text).join(''),question);
 return {schema:'dh-visible-span-index/v1',questionSHA256:sha(question),spans};
}
export function inspectAnnotation(question,index,annotation){
 assert.deepEqual(index,indexQuestion(question),'SOURCE_INDEX_DRIFT');
 assert(annotation&&typeof annotation==='object'&&!Array.isArray(annotation));
 assert.deepEqual(Object.keys(annotation).sort(),['assessment','opposingIds','supportingIds'].sort());
 assert(['SUPPORTED','CONFLICT','UNRESOLVED','INSUFFICIENT'].includes(annotation.assessment));
 const support=annotation.supportingIds,oppose=annotation.opposingIds,known=new Set(index.spans.map(x=>x.id));
 for(const a of [support,oppose]){assert(Array.isArray(a)&&a.length<=8);assert.equal(new Set(a).size,a.length);assert(a.every(x=>known.has(x)));}
 assert(support.every(x=>!oppose.includes(x)),'AMBIGUOUS_SPAN_POLARITY');
 if(annotation.assessment==='SUPPORTED')assert(support.length>0&&oppose.length===0);
 if(annotation.assessment==='CONFLICT')assert(support.length>0&&oppose.length>0);
 return {schema:'dh-visible-span-annotation-inspection/v1',questionSHA256:index.questionSHA256,assessment:annotation.assessment,selected:index.spans.filter(s=>support.includes(s.id)||oppose.includes(s.id)),semanticStatus:'UNVERIFIED',dispatchAllowed:false,fitAuthorized:false};
}
