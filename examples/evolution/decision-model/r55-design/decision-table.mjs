// R5.5 design-only predicates. Controller-verified findings; no scheduler, dispatch, product authority.
export function researchReadiness(s){
 const block=(reason)=>({status:"BLOCKED",reason,cells:[],comparison:"BLOCKED",portfolio:"BLOCKED",handoff:"BLOCKED",originalAggregate:"UNCHANGED_ORIGINAL_GATES",authority:"NONE"});
 const pin=x=>typeof x==="string"&&/^[a-f0-9]{64}$/.test(x);
 if(s?.scopeClass!=="SYNTHETIC_DOMAIN_RESEARCH"||s.active!==true||s.d01!==true||!s.scopeId||!pin(s.contract)||!pin(s.plan)||!Array.isArray(s.models)||!s.models.length||!Array.isArray(s.receipts))return block("SCOPE_OR_PLAN");
 const ids=s.models.map(m=>m.id);
 if(new Set(ids).size!==ids.length||s.models.some(m=>!m.id||!pin(m.identity)||typeof m.selected!=="boolean"||!["TECH_PASS","TECH_NO_GO","BLOCKED"].includes(m.tech)||typeof m.techExact!=="boolean"))return block("MODEL_SET");
 if(!["RESEARCH_D0_SUFFICIENT","RESEARCH_RESIDUAL_ADMITTED"].includes(s.domain)||s.d0ExactActual!==true)return block("D02");
 const residual=s.domain==="RESEARCH_RESIDUAL_ADMITTED";
 if(residual&&(s.d03!==true||!pin(s.protocol)||!s.models.some(m=>m.selected)))return block("D03_OR_SELECTION");
 const rows=s.receipts.filter(r=>r.scopeId===s.scopeId&&r.current===true);
 if(rows.some(r=>r.scopeClass!==s.scopeClass||r.contract!==s.contract||r.plan!==s.plan||r.protocol!==s.protocol||!ids.includes(r.modelId)||r.identity!==s.models.find(m=>m.id===r.modelId).identity||r.verified!==true))return block("CURRENT_RECEIPT_CONFLICT");
 const cells=[];
 for(const m of s.models){
  const rs=rows.filter(r=>r.modelId===m.id);if(rs.length>1)return block("DUPLICATE_CURRENT");
  const r=rs[0];
  if(r&&(!residual||!m.selected||!["RESEARCH_BASELINE_TERMINAL","TECH_NO_GO","BUDGET_INCOMPLETE","BLOCKED"].includes(r.status)))return block("ROUTE_CONFLICT");
  if(r?.status==="TECH_NO_GO"&&!(m.tech==="TECH_NO_GO"&&m.techExact))return block("TECH_CONFLICT");
  if(r?.status==="RESEARCH_BASELINE_TERMINAL"&&!(m.tech==="TECH_PASS"&&m.techExact&&m.compilerReady===true&&r.actualMatched===true&&r.coverageComplete===true&&r.witness===true&&["RESEARCH_FIT_TERMINAL","NO_FIT","FIT_PENDING","FIT_BLOCKED"].includes(r.fit)))return block("BASELINE_CONFLICT");
  let baseline="BLOCKED",fit="BLOCKED";
  if(!residual){baseline="SKIPPED_NO_MODEL";fit=baseline}
  else if(!m.selected){baseline="NOT_EVALUATED_BY_PLAN";fit=baseline}
  else if(m.tech==="TECH_NO_GO"&&m.techExact){if(r&&r.status!=="TECH_NO_GO")return block("TECH_CONFLICT");baseline="SKIPPED_TECH_NO_GO";fit=baseline}
  else if(r?.status==="RESEARCH_BASELINE_TERMINAL"){baseline=r.status;fit=r.fit}
  else if(r){baseline=r.status}
  else if(m.tech==="TECH_PASS"&&m.techExact&&m.compilerReady===true&&s.dispatch===true)baseline="READY_RESEARCH_BASELINE";
  cells.push({modelId:m.id,baseline,fit});
 }
 const selected=cells.filter(c=>s.models.find(m=>m.id===c.modelId).selected);
 const actual=selected.filter(c=>c.baseline==="RESEARCH_BASELINE_TERMINAL");
 const neg=selected.filter(c=>c.baseline==="SKIPPED_TECH_NO_GO");
 const comparison=!s.compareReady?"BLOCKED":!residual?"READY_NATIVE_ONLY":actual.length?"READY_SCOPED_RESEARCH_COMPARISON":neg.length===s.models.length?"ALL_RELEVANT_TECH_NO_GO":neg.length?"PARTIAL_TECH_NEGATIVE_ONLY":"BLOCKED";
 const terminal=c=>["SKIPPED_NO_MODEL","SKIPPED_TECH_NO_GO","NOT_EVALUATED_BY_PLAN"].includes(c.baseline)||c.baseline==="RESEARCH_BASELINE_TERMINAL"&&["RESEARCH_FIT_TERMINAL","NO_FIT"].includes(c.fit);
 const portfolio=cells.every(terminal)?"BOUNDED_PLAN_DISPOSITION_COMPLETE_NOT_ORIGINAL_AGGREGATE":"PARTIAL_REPORT_ONLY";
 const target=actual.find(c=>c.modelId===s.handoff?.modelId);
 const handoff=target&&terminal(target)&&comparison==="READY_SCOPED_RESEARCH_COMPARISON"&&s.handoff.exactSelectedCandidate===true&&s.handoff.originalWitness===true&&s.handoff.measuredTarget===true&&s.handoff.originalScopeCrosswalk===true?"SUBMIT_TO_UNCHANGED_ORIGINAL_GATE_NOT_QUALIFIED":"BLOCKED";
 return {status:"RESEARCH_ONLY",cells,comparison,portfolio,handoff,originalAggregate:"UNCHANGED_ORIGINAL_GATES",authority:"NONE"};
}
export function stagedDecision(x){
 const nonneg=n=>Number.isSafeInteger(n)&&n>=0;
 const stop=(reason)=>({status:"BLOCKED",reason,advance:false,authority:"NONE"});
 if(x?.preregistered!==true||![64,256,1000].includes(x.target)||![0,64,256].includes(x.prior)||x.prior>=x.target||!["EXACT_REUSE","REPLAY","CHANGED_CANDIDATE","INITIAL"].includes(x.mode))return stop("PLAN");
 if(x.target!==(x.prior===0?64:x.prior===64?256:1000)||x.prior===0&&x.mode!=="INITIAL"||x.prior>0&&x.mode==="INITIAL")return stop("SEQUENCE");
 if(x.mode==="EXACT_REUSE"&&x.exactUnchanged!==true)return stop("REUSE_IDENTITY");
 if(x.mode==="CHANGED_CANDIDATE"&&x.freshMatchedAllArms!==true)return stop("FRESH_MATCH_REQUIRED");
 const reused=x.mode==="EXACT_REUSE"?x.prior:0,needed=x.target-reused;
 if(!Array.isArray(x.arms)||x.arms.length<2||new Set(x.arms.map(a=>a.id)).size!==x.arms.length||!Array.isArray(x.plannedFamilies)||x.plannedFamilies.length!==x.target/2||new Set(x.plannedFamilies).size!==x.target/2)return stop("DENOMINATOR");
 const fields=["attempted","completed","budgetLimited","blocked","timeout","notRun","repeated"];
 if(!x.arms.every(a=>fields.every(k=>nonneg(a[k]))&&a.attempted===a.completed+a.budgetLimited+a.blocked+a.timeout&&a.attempted+a.notRun===needed&&Array.isArray(a.completeFamilies)&&new Set(a.completeFamilies).size===a.completeFamilies.length&&a.completeFamilies.every(f=>x.plannedFamilies.includes(f))&&2*a.completeFamilies.length<=a.completed+reused&&nonneg(a.hardFailures)&&nonneg(a.passCases)&&a.passCases<=a.completed+reused))return stop("ACCOUNTING");
 const paired=x.plannedFamilies.filter(f=>x.arms.every(a=>a.completeFamilies.includes(f))).length;
 const actualNew=x.arms.reduce((n,a)=>n+a.attempted+a.repeated,0);
 if(!Array.isArray(x.resources)||!x.resources.length||x.resources.some(r=>!r.name||![r.priorSpent,r.newSpent,r.cumulativeCap].every(nonneg)||r.priorSpent+r.newSpent>r.cumulativeCap)||new Set(x.resources.map(r=>r.name)).size!==x.resources.length)return stop("CUMULATIVE_CAP");
 const hard=x.arms.some(a=>a.hardFailures>0);
 const coverage=paired/(x.target/2);
 if(!x.criteria||typeof x.criteria.minPairCoverage!=="number"||x.criteria.minPairCoverage<=0||x.criteria.minPairCoverage>1||typeof x.criteria.minGain!=="number"||!Number.isFinite(x.criteria.minGain)||x.criteria.minGain<=0||x.criteria.minGain>1||typeof x.pairedGain!=="number"||!Number.isFinite(x.pairedGain)||x.pairedGain< -1||x.pairedGain>1)return stop("FROZEN_CRITERIA");
 const complete=coverage===1&&x.arms.every(a=>a.completed===needed&&a.budgetLimited===0&&a.blocked===0&&a.timeout===0&&a.notRun===0);
 const advance=!hard&&complete&&coverage>=x.criteria.minPairCoverage&&x.pairedGain>=x.criteria.minGain&&x.target<1000&&x.nextBudgetAuthorized===true;
 return {status:hard?"HARD_FAILURE":!complete?"BUDGET_OR_COVERAGE_INCOMPLETE":x.pairedGain<x.criteria.minGain?"STOP_NEGATIVE_OR_NO_GAIN":advance?"ADVANCE_BOUNDED_DEVELOPMENT":"COMPLETE_STAGE_NO_AUTOMATIC_ADVANCE",advance,reusedPerArm:reused,newRequiredPerArm:needed,actualNewExposures:actualNew,pairedFamilies:paired,plannedFamilies:x.target/2,coverage,independent:false,authority:"NONE"};
}
