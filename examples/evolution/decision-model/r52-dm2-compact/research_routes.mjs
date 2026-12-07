// Research-only compact context, native baseline and conservative grounded advice screen.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {bind,project,focus,digest} from './compact.mjs';
const clean=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
const grams=s=>{const q=Array.from(clean(s));return new Set(q.length<2?q:q.slice(1).map((v,i)=>q[i]+v))};
const sim=(a,b)=>{const x=grams(a),y=grams(b);return x.size+y.size?2*[...x].filter(v=>y.has(v)).length/(x.size+y.size):0};
const cmp=(a,b)=>a===b?0:a<b?-1:1;
const objKeys=(x,k)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join('|')===k.slice().sort().join('|');
export const TECHNICAL_TRAIN_SHA='cf4f5c52e775ccc63a82881082980eadab9a4d44fff07ee274f107e4cf190254';
export function loadTechnicalRows(bytes){
 assert.equal(createHash('sha256').update(bytes).digest('hex'),TECHNICAL_TRAIN_SHA,'TRAIN_PIN');
 const rows=JSON.parse(bytes);assert.equal(rows.length,120);assert.equal(new Set(rows.map(r=>r.family)).size,32);
 assert.equal(new Set(rows.map(r=>r.id)).size,rows.length);
 for(const r of rows){
  assert(objKeys(r,['id','family','stage','prompt','completion'])&&['PROPOSE','ADVISE'].includes(r.stage)&&r.prompt.stage===r.stage&&['en','zh'].includes(r.prompt.language));
  if(r.stage==='PROPOSE')assert(objKeys(r.prompt,['stage','language','question','requestIds','focusOptions','actionOptions'])&&objKeys(r.completion,['action','focus','requestIds'])&&focus.includes(r.completion.focus)&&r.completion.requestIds.every(k=>r.prompt.requestIds.includes(k)));
  else assert(objKeys(r.prompt,['stage','language','question','focus','observedQuoteFacts'])&&objKeys(r.completion,['focus','explanation'])&&r.prompt.focus===r.completion.focus);
 }
 return rows;
}
const signature=p=>Object.values(p.observedQuoteFacts??{}).map(v=>v.status).sort().join('|');
function ranked(rows,p){
 return rows.filter(r=>r.stage===p.stage&&r.prompt.language===p.language&&clean(r.prompt.question)!==clean(p.question)).map(r=>({r,similarity:sim(r.prompt.question,p.question)})).sort((a,b)=>b.similarity-a.similarity||cmp(a.r.id,b.r.id));
}
function entry(x){return {input:structuredClone(x.r.prompt),output:structuredClone(x.r.completion)}}
export function balancedContext(rows,p){
 assert(['PROPOSE','ADVISE'].includes(p.stage));
 const list=ranked(rows,p),used=new Set(),selected=[];
 const take=(group,items)=>{const x=items.find(z=>!used.has(z.r.family));if(x){used.add(x.r.family);selected.push({group,...x})}};
 if(p.stage==='PROPOSE')for(const f of focus)take(f,list.filter(x=>x.r.completion.focus===f));
 else{
  const same=list.filter(x=>x.r.prompt.focus===p.focus);
  for(const s of [...new Set(same.map(x=>signature(x.r.prompt)))].sort())take(s,same.filter(x=>signature(x.r.prompt)===s));
  // Prefer same focus; no gold result is inferred. If no sample exists, use no example.
 }
 return {examples:selected.map(entry),audit:selected.map(x=>({id:x.r.id,family:x.r.family,group:x.group,similarity:x.similarity})),status:selected.length?'TECHNICAL_TRAIN_CONTEXT':'NO_CONTEXT'};
}
// Same visible inputs, no reference focus. Nearest-neighbor intent baseline with abstention.
export function nativeProposal(rows,t){
 const p=project(t);
 const candidates=ranked(rows,p).filter(x=>x.r.prompt.requestIds.length===p.requestIds.length&&x.r.prompt.requestIds.every((id,i)=>id===p.requestIds[i]));
 const unique=new Map();for(const x of candidates){const k=digest(x.r.completion);if(!unique.has(k))unique.set(k,x)}
 const [a,b]=unique.values();
 if(!a||a.similarity<.18||(b&&a.similarity-b.similarity<.055))return {status:'ABSTAIN',proposal:{action:'ASK',focus:'clarifyCriterion',requestIds:[]},reason:'NO_CONFIDENT_MATCH',similarity:a?.similarity??0};
 const proposal=structuredClone(a.r.completion);bind(t,proposal);
 return {status:'RULE_MATCH',proposal,similarity:a.similarity,sourceId:a.r.id};
}
function checkedFacts(p){
 assert(objKeys(p,['stage','language','question','focus','observedQuoteFacts'])&&p.stage==='ADVISE'&&['en','zh'].includes(p.language)&&focus.includes(p.focus)&&p.focus!=='clarifyCriterion');
 const pairs=Object.entries(p.observedQuoteFacts);assert(pairs.length>=1&&pairs.length<=2);
 for(const [id,f] of pairs){
  assert(/^[AB]$/.test(id),'CATALOG_SCOPE_ID');
  if(f.status==='COMPLETE')assert(objKeys(f,['status','totalCents','remainingCents'])&&[f.totalCents,f.remainingCents].every(x=>Number.isSafeInteger(x)&&x>=0));
  else assert(objKeys(f,['status','reasonCode'])&&f.status==='REJECT'&&f.reasonCode==='BOOK_OVER_BUDGET');
 }return pairs.sort((a,b)=>cmp(a[0],b[0]));
}
// Native rendering is the authoritative factual part. The model may explain, never replace these facts.
export function nativeFacts(p){
 const pairs=checkedFacts(p),zh=p.language==='zh',lines=[];
 for(const [id,f] of pairs)lines.push(f.status==='COMPLETE'?(zh?`${id}：核验书款 ${f.totalCents} 分，余额 ${f.remainingCents} 分。`:`${id}: verified book spend ${f.totalCents} cents; remaining ${f.remainingCents} cents.`):(zh?`${id}：超出预算，报价被拒；无法提供核验金额。`:`${id}: budget limit exceeded; no verified amount is available.`));
 const fs=Object.fromEntries(pairs),both=fs.A?.status==='COMPLETE'&&fs.B?.status==='COMPLETE';
 if(p.focus==='increment'&&both){const n=fs.B.totalCents-fs.A.totalCents;lines.push(zh?`乙相对甲的增量开支为 ${n} 分。`:`Increment from A to B is ${n} cents.`)}
 if(p.focus==='largerRemaining'&&both){const n=fs.B.remainingCents-fs.A.remainingCents;lines.push(n===0?(zh?'两者余额相同。':'Both have equal headroom.'):(zh?`按结余比较，${n>0?'B':'A'} 余额较大；差额 ${Math.abs(n)} 分。`:`On remaining funds, ${n>0?'B':'A'} has greater headroom; gap ${Math.abs(n)} cents.`))}
 if(p.focus==='budgetBoundary'&&pairs.length===1&&pairs[0][1].status==='COMPLETE')lines.push(pairs[0][1].remainingCents===0?(zh?'恰好用完预算。':'The allowance is exactly exhausted.'):(zh?'仍有正余额。':'A positive buffer remains.'));
 return {facts:structuredClone(Object.fromEntries(pairs)),lines,explanation:lines.join(zh?'':' ')};
}
export function screenAdvice(p,output){
 const facts=nativeFacts(p);
 const reject=reason=>({status:'REJECT',reason,verifiedFacts:facts.facts,authoritativeText:facts.explanation,semanticStatus:'NOT_REVIEWED'});
 if(!objKeys(output,['focus','explanation'])||output.focus!==p.focus||typeof output.explanation!=='string'||!output.explanation.trim()||output.explanation.length>2048)return reject('SCHEMA_OR_FOCUS');
 let residual=output.explanation.normalize('NFKC');
 // Numeric-bearing model clauses must be verbatim known native clauses. No global allow-list of numbers.
 for(const line of facts.lines)residual=residual.replace(line.normalize('NFKC'),' ');
 if(/[\p{N}\p{Sc}]/u.test(residual))return reject('UNBOUND_NUMBER_OR_CURRENCY');
 // This does not prove number words, claims, relevance, language, or completeness. Never publish unchecked text.
 return {status:'SEMANTIC_REVIEW_REQUIRED',verifiedFacts:facts.facts,authoritativeText:facts.explanation,untrustedExplanation:output.explanation,semanticStatus:'NOT_REVIEWED'};
}
