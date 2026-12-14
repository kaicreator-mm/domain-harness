import assert from "node:assert/strict";
import {readFileSync,writeFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {renderNative} from "./native-report.mjs";
const [scopeFile,auditFile,out]=process.argv.slice(2);
const scope=JSON.parse(readFileSync(scopeFile)),raw=readFileSync(auditFile),audit=JSON.parse(raw);
const digest=x=>createHash("sha256").update(x).digest("hex");
assert.equal(digest(raw),scope.scopes[0].existingHarnessCapabilityEvidence.rawSHA256);
assert.equal(audit.rows.length,33);assert.equal(audit.modelCalls,0);assert.equal(audit.effects,0);
const scopes=new Map(scope.scopes.map(s=>[s.id,s])),results=[],seen=new Set(),checks=[];
for(const s of scope.scopes)assert.equal(audit.rows.filter(r=>r.scope===s.id).length,s.matchedMetricsAndBudget.cases);
for(const row of audit.rows){
 assert(!seen.has(row.id));seen.add(row.id);
 const s=scopes.get(row.scope),report=renderNative(row,s,row.receiptSHA256);
 assert.equal(report.status,row.actual.status);assert.equal(report.effects,0);assert.equal(report.evidence.receiptSHA256,row.receiptSHA256);
 assert.equal(report.evidence.workflowBlob,s.actualWorkflowPath.blob);
 if(row.actual.status==="COMPLETE"){
  for(const [k,v] of Object.entries(row.expected.value??{})){
   if(k==="ruleId")assert.equal(report.matchedRule.id,v);
   else if(k==="ceiling")assert.equal(report.matchedRule.ceiling,v);
   else assert.deepEqual(report.observed[k],v);
  }
  assert.equal(report.reason,null);assert.equal(report.missingInputs.length,0);
 }else{assert.equal(report.observed,null);assert.equal(report.reason.code,row.actual.reason.code)}
 if(row.scope==="repair-quote")assert(report.limitations[0].includes("not authorization"));
 if(row.scope==="water-hardness")assert(report.limitations[0].includes("not a direct edge"));
 if(row.scope==="air-quality")assert(report.limitations[0].includes("no health advice"));
 assert.deepEqual(report,renderNative(row,s,row.receiptSHA256));
 results.push(report);
}
const row=audit.rows[0],s=scopes.get(row.scope),p=row.receiptSHA256;
function rejects(name,x,sc,pin,reason){assert.throws(()=>renderNative(x,sc,pin),new RegExp(reason));checks.push(name)}
function repin(x){const {receiptSHA256,...b}=x;return {...b,receiptSHA256:digest(JSON.stringify(b))}}
rejects("tampered receipt",{...row,actual:{...row.actual,status:"WAIT"}},s,p,"RECEIPT_HASH");
rejects("wrong trusted digest",row,s,"f".repeat(64),"RECEIPT_PIN");
rejects("foreign scope",row,scopes.get("air-quality"),p,"SCOPE");
let x=repin({...row,effects:1});rejects("effects prohibited",x,s,x.receiptSHA256,"RECEIPT_SCHEMA");
x=repin({...row,actual:{...row.actual,value:{...row.actual.value,quote:999}}});rejects("invalid success quote",x,s,x.receiptSHA256,"REPAIR_VALUE");
x=repin({...row,counters:{...row.counters,usedRule:{...row.counters.usedRule,source:{id:"foreign",revision:"v1"}}}});rejects("foreign rule",x,s,x.receiptSHA256,"REPAIR_RULE");
const a=audit.rows.find(r=>r.id==="air-boundary-50");x=repin({...a,actual:{...a.actual,value:{...a.actual.value,day:999}}});rejects("stale AQI",x,scopes.get(a.scope),x.receiptSHA256,"AQI_VALUE");
const w=audit.rows.find(r=>r.id==="water-a");x=repin({...w,actual:{...w.actual,value:{...w.actual.value,rule:{...w.actual.value.rule,source:{...w.actual.value.rule.source,revision:"foreign"}}}}});rejects("foreign water revision",x,scopes.get(w.scope),x.receiptSHA256,"WATER_VALUE");
const n=audit.rows.find(r=>r.id==="repair-pending");x=repin({...n,actual:{...n.actual,value:{approved:true}}});rejects("non-success cannot carry value",x,s,x.receiptSHA256,"NON_SUCCESS_SCHEMA");
const summary={status:"PASS_SCOPED_HISTORICAL_RECEIPT_RENDERER",rows:results.length,scopeCounts:Object.fromEntries(scope.scopes.map(s=>[s.id,results.filter(r=>r.scope===s.id).length])),statusCounts:Object.fromEntries([...new Set(results.map(r=>r.status))].map(s=>[s,results.filter(r=>r.status===s).length])),rejected:checks,sourceRawSHA256:digest(raw),newNativeWorkflowCalls:0,newModelCalls:0,effects:0,qualification:"NOT_QUALIFIED",heldout:"NOT_READ",limits:"Historical synthetic actual receipts; not independent reference, no new residual admission or proof of production outcomes."};
writeFileSync(out,JSON.stringify({summary,results},null,2)+"\n");console.log(JSON.stringify(summary));
