import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
export const kinds=['knowledge','model','dataset','recipe','tool','evidence','experience'];
export const purposes=['metadata','technical-replay','train-only-reuse-verification','fit','calibration','development','future-evaluation','production-adoption','redistribution'];
const states=['METADATA_ONLY','TECHNICAL_REPLAY_REFERENCE','HISTORICAL_VERIFICATION_ONLY','HOLD','DOMAIN_OWNED'];
const splits=['train','cal','dev','future','unknown','mixed'];
const sha=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x),git=x=>typeof x==='string'&&/^[a-f0-9]{40}$/.test(x);
const plain=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const string=x=>typeof x==='string'&&x.length>0&&x.length<=1024&&x.trim()===x&&Array.from(x).every(c=>c.charCodeAt(0)>=32);
const keys=(x,req,opt=[])=>plain(x)&&req.every(k=>Object.hasOwn(x,k))&&Object.keys(x).every(k=>req.includes(k)||opt.includes(k));
const path=x=>string(x)&&!x.startsWith('/')&&!x.includes('\\')&&!x.includes(':')&&x.split('/').every(p=>p&&p!=='.'&&p!=='..');
const pin=x=>keys(x,['head','path','blob'],['sha256'])&&git(x.head)&&path(x.path)&&git(x.blob)&&(!Object.hasOwn(x,'sha256')||sha(x.sha256));
const unique=a=>Array.isArray(a)&&new Set(a).size===a.length;
const id=x=>string(x)&&/^[A-Za-z0-9._:/@-]+$/.test(x);
const nonemptyStrings=x=>unique(x)&&x.length>0&&x.every(string);
const details={
 knowledge:x=>keys(x,['schema','revision','factAuthority'])&&[x.schema,x.revision,x.factAuthority].every(string),
 model:x=>keys(x,['architecture','schema','recipe','artifactSha256','runtimeSha256','projection','role','provenance'])&&[x.architecture,x.schema,x.recipe,x.projection,x.role,x.provenance].every(string)&&sha(x.artifactSha256)&&sha(x.runtimeSha256),
 dataset:x=>keys(x,['split','familyNamespace','familyIsolation','exposure','contractDigest'])&&splits.includes(x.split)&&string(x.familyNamespace)&&['VERIFIED','UNESTABLISHED'].includes(x.familyIsolation)&&['EXPOSED','NOT_ESTABLISHED','SEALED'].includes(x.exposure)&&(x.contractDigest===null||sha(x.contractDigest)),
 recipe:x=>keys(x,['recipeId','schema','externalTraining','recipeRevision'])&&[x.recipeId,x.schema,x.recipeRevision].every(string)&&typeof x.externalTraining==='boolean',
 tool:x=>keys(x,['package','symbol','contract','effect'])&&[x.package,x.symbol,x.contract].every(string)&&['PURE','READ_ONLY','HOST_EFFECT'].includes(x.effect),
 evidence:x=>keys(x,['result','tier','denominator','claim'])&&['PASS','NEGATIVE','HOLD','UNKNOWN'].includes(x.result)&&['DIRECT_RECEIPT','SOURCE_REPORTED','METADATA_ONLY'].includes(x.tier)&&(x.denominator===null||Number.isSafeInteger(x.denominator)&&x.denominator>=0)&&string(x.claim),
 experience:x=>keys(x,['attempt','result','lesson','tier'])&&[x.attempt,x.result,x.lesson].every(string)&&['DIRECT_RECEIPT','SOURCE_REPORTED','METADATA_ONLY'].includes(x.tier)
};
export function validateAsset(a){
 const errors=[],check=(ok,code)=>{if(!ok)errors.push(code);};
 if(!keys(a,['id','revision','kind','scope','source','license','access','qualification','references','details']))return ['ASSET_FIELDS'];
 check(id(a.id)&&id(a.revision)&&id(a.scope),'IDENTITY');
 check(kinds.includes(a.kind),'KIND');check(pin(a.source),'SOURCE_PIN');
 check(keys(a.license,['status','identifier'])&&['KNOWN','UNVERIFIED','RESTRICTED'].includes(a.license.status)&&((a.license.status==='KNOWN'&&string(a.license.identifier))||(a.license.status!=='KNOWN'&&a.license.identifier===null)),'LICENSE');
 const access=a.access;
 check(keys(access,['state','purposes','receipt'],['reason'])&&states.includes(access.state)&&nonemptyStrings(access.purposes)&&access.purposes.every(p=>purposes.includes(p))&&(access.receipt===null||pin(access.receipt))&&(!Object.hasOwn(access,'reason')||string(access.reason)),'ACCESS');
 const q=a.qualification;
 check(keys(q,['state','evidence','limitations'])&&['UNASSESSED','TECHNICAL_ONLY','HISTORICAL_HOLD','RESEARCH_ONLY'].includes(q.state)&&Array.isArray(q.evidence)&&q.evidence.every(pin)&&nonemptyStrings(q.limitations),'QUALIFICATION');
 check(Array.isArray(a.references)&&a.references.every(pin),'REFERENCES');
 check(kinds.includes(a.kind)&&Boolean(details[a.kind](a.details)),'KIND_DETAILS');
 if(errors.length)return errors;
 // Metadata is not an authorization object. These constraints bound claims made by this manifest.
 const allowed={METADATA_ONLY:['metadata'],TECHNICAL_REPLAY_REFERENCE:['metadata','technical-replay'],HISTORICAL_VERIFICATION_ONLY:['metadata','train-only-reuse-verification'],HOLD:['metadata'],DOMAIN_OWNED:['metadata']};
 check(access.purposes.includes('metadata')&&access.purposes.every(x=>allowed[access.state].includes(x)),'PURPOSE_ESCALATION');
 check(access.state!=='HOLD'||q.state==='HISTORICAL_HOLD','HOLD_STATE');
 check(access.state!=='TECHNICAL_REPLAY_REFERENCE'||(q.state==='TECHNICAL_ONLY'&&access.receipt!==null&&q.evidence.length>0),'REPLAY_EVIDENCE_REQUIRED');
 check(access.state!=='HISTORICAL_VERIFICATION_ONLY'||(a.kind==='dataset'&&a.details.split==='train'&&access.receipt!==null),'VERIFICATION_ONLY_TRAIN');
 if(a.kind==='dataset'){
  check(a.details.split!=='mixed'||access.state==='METADATA_ONLY'||access.state==='HOLD','MIXED_PAYLOAD');
  check(a.details.exposure!=='EXPOSED'||!access.purposes.includes('future-evaluation'),'EXPOSED_NOT_BLIND');
 }
 return errors;
}
export function validateCatalog(c){
 if(!keys(c,['schema','sourceCatalog','assets'])||c.schema!=='dh-domain-assets/v1'||!pin(c.sourceCatalog)||!Array.isArray(c.assets)||!c.assets.length)return ['CATALOG_FIELDS'];
 const errors=[],seen=new Set();
 for(const a of c.assets){
  const e=validateAsset(a);errors.push(...e.map(x=>String(a?.id)+':'+x));
  if(e.length===0){const key=JSON.stringify([a.id,a.revision,a.scope]);if(seen.has(key))errors.push(a.id+':DUPLICATE_IDENTITY');seen.add(key);}
 }
 return errors;
}
// Deliberately returns only metadata discovery or review eligibility; never grants access/effects.
// Source truth, licence, data admission, currentness and host authority must be independently verified.
export function assessUse(a,request){
 if(validateAsset(a).length||!keys(request,['id','revision','scope','purpose'])||!purposes.includes(request.purpose))return {status:'DENIED',reason:'INVALID_CONTRACT'};
 if(a.id!==request.id||a.revision!==request.revision||a.scope!==request.scope)return {status:'DENIED',reason:'IDENTITY_SCOPE_MISMATCH'};
 if(request.purpose==='metadata')return {status:'METADATA_ONLY',reason:'NO_PAYLOAD_ACCESS'};
 if(!a.access.purposes.includes(request.purpose)||a.access.state==='HOLD')return {status:'DENIED',reason:'PURPOSE_NOT_IN_SCOPE'};
 return {status:'REQUIRES_INDEPENDENT_HOST_AUTHORIZATION',reason:'REFERENCE_NOT_GRANT'};
}
export function digestBytes(bytes){return createHash('sha256').update(bytes).digest('hex');}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const p=process.argv[2];if(!p)throw Error('usage: node validate.mjs catalog.json');
 const c=JSON.parse(readFileSync(p,'utf8')),errors=validateCatalog(c);
 console.log(JSON.stringify({status:errors.length?'INVALID':'ASSET_METADATA_VALID',assets:c?.assets?.length??0,errors,authorizationGranted:false}));
 if(errors.length)process.exitCode=1;
}
