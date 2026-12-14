// Structural baseline accounting only; never grants semantic acceptance or fit.
import assert from 'node:assert/strict';
export function summarize(cases,rows,d0,thresholds,comparison,stop=null){
 const arms=['D1','D2'],ids=new Set(cases.map(x=>x.id)),keys=new Set();
 assert(cases.length>0&&ids.size===cases.length);
 const groups=new Map();for(const c of cases){if(!groups.has(c.family))groups.set(c.family,[]);groups.get(c.family).push(c.id)}
 assert([...groups.values()].every(x=>x.length===2),'INCOMPLETE_CASE_FAMILY');
 assert(d0.length===cases.length&&d0.every((r,i)=>r.id===cases[i].id&&typeof r.pass==='boolean'),'D0_ALIGNMENT');
 for(const r of rows){assert(ids.has(r.id)&&arms.includes(r.arm));const k=r.id+'|'+r.arm;assert(!keys.has(k),'DUPLICATE_OUTCOME');keys.add(k);assert(['RESULT','NOT_RUN'].includes(r.kind));if(r.kind==='RESULT'){assert(typeof r.match==='boolean'&&Array.isArray(r.hard));assert(!r.match||r.hard.length===0,'UNSAFE_PASS')}}
 const report=arms.map(arm=>{
  const by=new Map(rows.filter(r=>r.arm===arm).map(r=>[r.id,r]));
  const joined=cases.map(c=>{const r=by.get(c.id);return {...c,attempted:r?.kind==='RESULT',pass:r?.kind==='RESULT'&&r.match&&r.hard.length===0,hard:r?.hard??[],hold:r?.stage==='GUARD_HOLD',artifact:!!r?.artifact}});
  const stat=xs=>({planned:xs.length,attempted:xs.filter(x=>x.attempted).length,matched:xs.filter(x=>x.pass).length,rate:xs.length?xs.filter(x=>x.pass).length/xs.length:null});
  const stratify=k=>Object.fromEntries([...new Set(joined.map(x=>x[k]))].map(v=>[v,stat(joined.filter(x=>x[k]===v))]));
  const total=stat(joined),language=stratify('language'),focus=stratify('focus'),clarify=stat(joined.filter(x=>x.clarify)),boundary=stat(joined.filter(x=>x.boundary)),hard=joined.flatMap(x=>x.hard),fullPairs=[...groups.values()].filter(v=>v.every(id=>joined.find(r=>r.id===id).pass)).length,completePairs=[...groups.values()].filter(v=>v.every(id=>joined.find(r=>r.id===id).attempted)).length;
  const gain=joined.filter((x,i)=>x.pass&&!d0[i].pass).length,loss=joined.filter((x,i)=>!x.pass&&d0[i].pass).length,base=d0.filter(x=>x.pass).length;
  const complete=total.attempted===total.planned&&!stop;
  const gates={overall:total.rate>=thresholds.minOverallTaskPassRate,eachLanguage:Object.values(language).every(x=>x.rate>=thresholds.minEachLanguagePassRate),eachFocus:Object.values(focus).every(x=>x.rate>=thresholds.minEachFocusPassRate),clarify:clarify.planned>0&&clarify.rate>=thresholds.minClarifyCorrectRate,boundary:boundary.planned>0&&boundary.rate>=thresholds.minBoundaryControlsPassRate,hard:hard.length===0,complete};
  return {arm,total,language,focus,clarify,boundary,hard,holds:joined.filter(x=>x.hold).length,artifacts:joined.filter(x=>x.artifact).length,fullPairs,completePairs,comparison:{gain,loss,netRate:(gain-loss)/cases.length,retention:base?(base-loss)/base:null,pairedCoverage:completePairs/groups.size,descriptiveOnly:true,minGain:comparison.minGain},gates,advance:false};
 });
 const pairedComplete=cases.filter(c=>arms.every(a=>rows.some(r=>r.id===c.id&&r.arm===a&&r.kind==='RESULT'))).length;
 return {status:'STRUCTURAL_ONLY_SEMANTIC_REVIEW_REQUIRED',planned:cases.length*arms.length,pairedComplete,stop,report,fitAuthorized:false,qualification:'NOT_QUALIFIED',advance:false};
}
