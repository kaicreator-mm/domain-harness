// Research-only compiler: pure in-memory projection, no data loading or model calls.
// A caller must authenticate source rights, lineage and annotation receipts before use.
import {createHash} from 'node:crypto';
const hash=x=>createHash('sha256').update(x).digest('hex');
const nonempty=x=>typeof x==='string'&&x.trim().length>0;
const hex=x=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
const fields=['availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence'];
const canonical=x=>JSON.stringify(x);
const system='Classify the requested inventory information, not the inventory facts. Return JSON with focus (a list from availability, partial_quantity, shortfall, reservation_authority, stock_evidence, policy_evidence), or ask=true and empty focus when the request cannot be resolved. Never predict stock, permission consumption, reservation or executable action.';
const invalid=reason=>({status:'HOLD',reason,rows:[],fitAuthorized:false,dispatch:false});
const norm=x=>x.normalize('NFKC').trim().replace(/\s+/gu,' ').toLowerCase();
function keys(r){
 if(!r||!nonempty(r.family)||!nonempty(r.templateGroup)||!nonempty(r.translationGroup))return null;
 return ['family:'+r.family,'template:'+r.templateGroup,'translation:'+r.translationGroup];
}
function label(x){
 if(!x||typeof x!=='object'||Array.isArray(x)||Object.keys(x).sort().join(',')!=='ask,focus'||typeof x.ask!=='boolean'||!Array.isArray(x.focus))return null;
 if(x.ask)return x.focus.length===0?{ask:true,focus:[]}:null;
 if(!x.focus.length||x.focus.some(v=>!fields.includes(v))||new Set(x.focus).size!==x.focus.length)return null;
 return {ask:false,focus:fields.filter(k=>x.focus.includes(k))};
}
export function compileInventoryIntent(rows,excludedGroupMetadata){
 if(!Array.isArray(rows)||!rows.length||!Array.isArray(excludedGroupMetadata)||!excludedGroupMetadata.length)return invalid('MISSING_SOURCE_OR_SPLIT_METADATA');
 // Only cal/dev group identities are accepted here. Never load independent/test content.
 const excluded=new Set();
 for(const r of excludedGroupMetadata){
  if(!r||Object.keys(r).some(k=>!['split','family','templateGroup','translationGroup'].includes(k))||!['cal','dev'].includes(r.split))return invalid('EXCLUDED_METADATA_ONLY');
  const g=keys(r);if(!g)return invalid('MISSING_EXCLUDED_LINEAGE');
  for(const k of g)excluded.add(k);
 }
 const familyMap=new Map(),questionMap=new Map(),caseIds=new Set();
 for(const r of rows){
  const g=keys(r),target=label(r?.label);
  if(!g||r.split!=='train'||r.domain!=='inventory-fulfillment'||!['en','zh'].includes(r.language)||!nonempty(r.question)||!nonempty(r.caseId)||!hex(r.sourceDigest)||!hex(r.annotationDigest)||!target)return invalid('ROW_CONTRACT');
  // Fail closed instead of silently filtering collision or a hold.
  if(r.disposition!=='ACCEPT_CANDIDATE'||r.rights!=='RESEARCH_TRAIN_ALLOWED'||r.lineageStatus!=='GROUP_BOUND')return invalid('UNADMITTED_CANDIDATE');
  if(g.some(k=>excluded.has(k)))return invalid('CROSS_SPLIT_GROUP');
  if(caseIds.has(r.caseId))return invalid('DUPLICATE_CASE');
  caseIds.add(r.caseId);
  const q=norm(r.question),identity=canonical([r.language,q]),signature=canonical([g,target]);
  const previous=questionMap.get(identity);
  if(previous!==undefined&&previous!==signature)return invalid('VISIBLE_QUESTION_CONFLICT_OR_CROSS_FAMILY_DUPLICATE');
  questionMap.set(identity,signature);
  const prev=familyMap.get(r.family);
  if(prev){
   // Multiple host worlds must share the exact visible question and language target.
   if(prev.identity!==identity||prev.question!==r.question||prev.signature!==signature)return invalid('FAMILY_VARIANT_CONFLICT');
   prev.cases.push({caseId:r.caseId,sourceDigest:r.sourceDigest,annotationDigest:r.annotationDigest});
  }else familyMap.set(r.family,{identity,question:r.question,signature,language:r.language,target,groups:g,cases:[{caseId:r.caseId,sourceDigest:r.sourceDigest,annotationDigest:r.annotationDigest}]});
 }
 const result=[...familyMap.entries()].sort(([a],[b])=>a.localeCompare(b)).map(([family,x])=>{
  const messages=[{role:'system',content:system},{role:'user',content:x.question},{role:'assistant',content:canonical(x.target)}];
  return {family,language:x.language,groups:x.groups,cases:x.cases.sort((a,b)=>a.caseId.localeCompare(b.caseId)),messages,lossRole:'assistant',exampleDigest:hash(canonical(messages))};
 });
 // The output is a candidate training projection, not proof the supplied claims are authentic.
 return {status:'SFT_PROJECTION_CANDIDATE',rows:result,sourceCases:caseIds.size,visibleExamples:result.length,fitAuthorized:false,dispatch:false,qualification:'NOT_QUALIFIED'};
}
