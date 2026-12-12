// Common model profile/adapter interface. Planning and historical receipt regression only.
// Real dispatch must use separate approved finite contract, lease and exact executable.
import assert from "node:assert/strict";
import {isDeepStrictEqual} from "node:util";
const fields=["architecture","ggufArchitecture","revision","modelSHA256","bytes","quantization","runtimeCommit","serverSHA256","linkageReceiptSHA256","device"];
const stages=["acquisition","inventory","runtime","compiler","fit","reload","evaluation"];
const keys=(x,ks)=>x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).sort().join("|")===ks.slice().sort().join("|");
const str=x=>typeof x==="string"&&x.trim().length>0;
const hex=(x,n)=>typeof x==="string"&&x.length===n&&/^[0-9a-f]+$/.test(x);
const artifact=["revision","modelSHA256","bytes"],tensor=[...artifact,"architecture","ggufArchitecture","quantization"],runtime=[...tensor,"runtimeCommit","serverSHA256","linkageReceiptSHA256","device"];
const dependencies={acquisition:artifact,inventory:tensor,runtime,compiler:[...tensor,"runtimeCommit","serverSHA256","linkageReceiptSHA256"],fit:runtime,reload:runtime,evaluation:runtime};
const upstream={acquisition:[],inventory:["acquisition"],runtime:["inventory"],compiler:["inventory"],fit:["runtime","compiler"],reload:["fit"],evaluation:["runtime","compiler","reload"]};
const states=new Set(["VERIFIED_HISTORICAL","SCOPED_STATIC","SCOPED_ACTUAL","SCOPED_VOCAB_ONLY","PARTIAL_NEUTRAL_ZERO_SCALE_PENDING","BLOCKED_REAL_RESIDUAL_AND_REFERENCE","FIXTURE_ONLY"]);
export function validateProfiles(data){
 assert(data?.schema==="dh-model-profiles/v1"&&Array.isArray(data.profiles)&&data.profiles.length&&data.refs&&typeof data.refs==="object","PROFILES");
 for(const v of Object.values(data.refs))assert(keys(v,["commit","path","blob"])&&hex(v.commit,40)&&str(v.path)&&hex(v.blob,40),"SOURCE_PIN");
 const ids=new Set();
 for(const p of data.profiles){
  assert(keys(p,["id","backend","kind","identity","capabilities","qualification"])&&str(p.id)&&!ids.has(p.id)&&str(p.backend)&&["REAL_HISTORICAL","SYNTHETIC_FIXTURE"].includes(p.kind)&&p.qualification==="NOT_QUALIFIED","PROFILE");
  ids.add(p.id);const i=p.identity;assert(keys(i,fields)&&fields.filter(k=>k!=="bytes").every(k=>str(i[k]))&&Number.isSafeInteger(i.bytes)&&i.bytes>0,"IDENTITY");
  assert(hex(i.revision,40)&&hex(i.runtimeCommit,40)&&["modelSHA256","serverSHA256","linkageReceiptSHA256"].every(k=>hex(i[k],64)),"IDENTITY_PIN");
  assert(keys(p.capabilities,stages),"STAGE_COVERAGE");
  for(const [s,c] of Object.entries(p.capabilities)){
   assert(keys(c,["state","refs"])&&states.has(c.state)&&Array.isArray(c.refs)&&new Set(c.refs).size===c.refs.length&&c.refs.every(k=>Object.hasOwn(data.refs,k)),"CAPABILITY");
   if(p.kind==="SYNTHETIC_FIXTURE")assert(c.state==="FIXTURE_ONLY"&&c.refs.length===0,"FIXTURE_PROMOTION");
   else assert(c.state!=="FIXTURE_ONLY"&&(c.state.startsWith("BLOCKED")||c.refs.length>0),"REAL_EVIDENCE");
  }
 }
 return data.profiles;
}
export function createRegistry(data,adapters){
 const profiles=validateProfiles(data),byId=new Map(profiles.map(p=>[p.id,p])),byBackend=new Map();
 for(const a of adapters){
  assert(str(a.id)&&str(a.architecture)&&["REAL_HISTORICAL","SYNTHETIC_FIXTURE"].includes(a.kind)&&typeof a.regress==="function"&&!byBackend.has(a.id),"BACKEND");
  byBackend.set(a.id,a);
 }
 function resolve(id){
  const p=byId.get(id);if(!p)return {status:"BLOCKED_UNKNOWN_MODEL"};
  const a=byBackend.get(p.backend);if(!a||a.architecture!==p.identity.architecture||a.kind!==p.kind)return {status:"BLOCKED_UNKNOWN_OR_MISMATCHED_BACKEND"};
  return {status:"RESOLVED_FOR_RESEARCH_PLANNING",profile:structuredClone(p),adapter:a};
 }
 return {
  plan(id,stage){
   if(!stages.includes(stage))return {status:"BLOCKED_UNKNOWN_STAGE"};
   const x=resolve(id);if(!x.profile)return x;
   return {status:"REQUIRES_EXACT_EVIDENCE_AND_SEPARATE_DISPATCH",modelId:id,stage,capability:x.profile.capabilities[stage],backend:x.profile.backend,authority:"NONE"};
  },
  regress(id,receipts){
   const x=resolve(id);if(!x.profile)return x;
   const result=x.adapter.regress(x.profile,receipts);
   assert(result?.qualification==="NOT_QUALIFIED"&&result?.dispatch===false,"BACKEND_PROMOTION");
   return result;
  }
 };
}
// Diff the registered profile plus referenced evidence, not only caller-supplied altered key names.
export function profileMigration(before,after){
 const old=validateProfiles(before),next=validateProfiles(after),a=new Map(old.map(x=>[x.id,x])),b=new Map(next.map(x=>[x.id,x]));
 return [...new Set([...a.keys(),...b.keys()])].map(id=>{
  const x=a.get(id),y=b.get(id);
  if(!x||!y)return {id,status:x?"REMOVED":"ADDED",affected:[...stages],unchanged:[],changedPins:[]};
  const changedPins=fields.filter(k=>x.identity[k]!==y.identity[k]),affected=[];
  for(const s of stages){
   const c=x.capabilities[s],d=y.capabilities[s];
   const refChanged=!isDeepStrictEqual(c.refs.map(k=>before.refs[k]),d.refs.map(k=>after.refs[k]));
   if(x.backend!==y.backend||x.kind!==y.kind||changedPins.some(k=>dependencies[s].includes(k))||c.state!==d.state||refChanged||upstream[s].some(k=>affected.includes(k)))affected.push(s);
  }
  return {id,status:affected.length?"REVALIDATE_AFFECTED":"EXACT_PROFILE_MATCH_SCOPE_AUDIT_REQUIRED",affected,unchanged:stages.filter(s=>!affected.includes(s)),changedPins};
 });
}
