import {createHash} from "node:crypto";
const digest=x=>createHash("sha256").update(JSON.stringify(x)).digest("hex");
const need=(ok,reason)=>{if(!ok)throw Error(reason)};
const obj=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const str=x=>typeof x==="string"&&x.length>0;
const integer=Number.isSafeInteger;
const statuses=new Set(["COMPLETE","ASK","WAIT","UNKNOWN","REJECT","FAILED"]);
const required={
 "repair-quote":["tenant","intents","service","source","policyRevision","asOf","quote","inspection"],
 "air-quality":["station","scheme","requestedDay","observation"],
 "water-hardness":["sample","revision","day"]
};
function fields(x,keys){need(obj(x)&&keys.every(k=>Object.hasOwn(x,k)),"MISSING_OUTCOME_FIELDS");return Object.fromEntries(keys.map(k=>[k,x[k]]))}
function arrayStrings(x){return Array.isArray(x)&&x.every(str)}
// Caller must supply a receipt digest from a verified, frozen raw artifact.
export function renderNative(row,scope,expectedDigest){
 need(obj(row)&&obj(scope)&&Object.hasOwn(required,scope.id)&&row.scope===scope.id,"SCOPE");
 need(str(row.id)&&typeof expectedDigest==="string"&&/^[a-f0-9]{64}$/.test(expectedDigest)&&row.receiptSHA256===expectedDigest,"RECEIPT_PIN");
 const {receiptSHA256,...body}=row;need(digest(body)===expectedDigest,"RECEIPT_HASH");
 need(row.effects===0&&obj(row.input)&&obj(row.input.request)&&obj(row.actual)&&statuses.has(row.actual.status),"RECEIPT_SCHEMA");
 const q=row.input.request,a=row.actual,missing=required[scope.id].filter(k=>!Object.hasOwn(q,k)||q[k]===null);
 const result={schema:"dh-native-structured-report/v1",scope:scope.id,id:row.id,status:a.status,evidence:{receiptSHA256:expectedDigest,workflowPath:scope.actualWorkflowPath.path,workflowBlob:scope.actualWorkflowPath.blob},requestIdentity:{},reason:null,missingInputs:missing,observed:null,matchedRule:null,limitations:[],effects:0};
 if(scope.id==="repair-quote"){
  result.requestIdentity=fields(Object.fromEntries(["tenant","service","source","policyRevision","asOf"].map(k=>[k,q[k]??null])),["tenant","service","source","policyRevision","asOf"]);
  result.limitations=["Quote decision is read-only; not authorization to perform repair."];
  if(a.status==="COMPLETE"){
   const v=fields(a.value,["tenant","quote","ceiling","approved","ruleId"]),rule=row.counters?.usedRule;
   need(v.approved===true&&integer(v.quote)&&integer(v.ceiling)&&v.quote<=v.ceiling&&v.tenant===q.tenant&&v.quote===q.quote,"REPAIR_VALUE");
   need(obj(rule)&&rule.id===v.ruleId&&rule.tenant===v.tenant&&rule.service===q.service&&rule.ceiling===v.ceiling&&rule.source?.id===q.source&&rule.source?.revision===q.policyRevision&&integer(q.asOf)&&rule.validity?.from<=q.asOf&&q.asOf<=rule.validity?.to,"REPAIR_RULE");
   result.observed=v;result.matchedRule=fields(rule,["id","tenant","service","ceiling","source","validity"]);
  }else if(row.counters?.usedRule){
   const rule=row.counters.usedRule;
   need(a.status==="REJECT"&&a.reason?.code==="REPAIR_QUOTE_OVER_LIMIT"&&rule.tenant===q.tenant&&rule.service===q.service&&rule.source?.id===q.source&&rule.source?.revision===q.policyRevision&&integer(q.quote)&&q.quote>rule.ceiling&&rule.validity?.from<=q.asOf&&q.asOf<=rule.validity?.to,"REPAIR_REJECT_RULE");
   result.matchedRule=fields(rule,["id","tenant","service","ceiling","source","validity"]);
  }
 }else if(scope.id==="air-quality"){
  result.requestIdentity={station:q.station??null,scheme:q.scheme??null,requestedDay:q.requestedDay??null};
  result.limitations=["Classification of supplied example observation only; no health advice or real-time measurement."];
  if(a.status==="COMPLETE"){
   const v=fields(a.value,["station","index","day","category","evidence"]),e=v.evidence;
   need(v.station===q.station&&v.index===q.observation?.index&&v.day===q.requestedDay&&v.day===q.observation?.day&&integer(v.index)&&obj(e)&&obj(e.rule)&&e.rule.category===v.category&&e.rule.min<=v.index&&v.index<=e.rule.max&&e.observationSource===q.observation?.source,"AQI_VALUE");
   result.observed={station:v.station,index:v.index,day:v.day,category:v.category,observationSource:e.observationSource};result.matchedRule={...fields(e.rule,["category","min","max"]),source:fields(e.source,["url","scale","captured"])};
  }
 }else{
  result.requestIdentity={network:row.input.network??null,sample:q.sample??null,revision:q.revision??null,day:q.day??null};
  result.limitations=["Similarity is not causality; bounded directed reachability is not a direct edge or causal link; no drinking safety inference."];
  if(a.status==="COMPLETE"){
   const v=fields(a.value,["sample","category","rule","similar","downstream"]);
   need(v.sample===q.sample&&str(row.input.network)&&v.rule?.category===v.category&&v.rule?.source?.revision===q.revision&&arrayStrings(v.similar)&&arrayStrings(v.downstream),"WATER_VALUE");
   result.observed={sample:v.sample,category:v.category,similar:v.similar,downstream:v.downstream};result.matchedRule={...fields(v.rule,["category","min","max"]),source:fields(v.rule.source,["url","revision","unit"])};
  }
 }
 if(a.status!=="COMPLETE"){need(!Object.hasOwn(a,"value")&&str(a.reason?.code)&&str(a.reason?.message),"NON_SUCCESS_SCHEMA");result.reason=fields(a.reason,["code","message"]);need(result.observed===null,"NON_SUCCESS_VALUE")}
 else{need(result.observed!==null&&result.matchedRule!==null&&missing.length===0,"INCOMPLETE_SUCCESS")}
 return result;
}
