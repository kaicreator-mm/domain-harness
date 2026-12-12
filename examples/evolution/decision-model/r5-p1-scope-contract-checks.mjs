// Design fixture checks only, not scheduler or actual model/qualification tests.
// Usage: node examples/evolution/decision-model/r5-p1-scope-contract-checks.mjs <prior-r5-json> <revised-r5-json>
import {readFileSync} from 'node:fs';
function check(before,after){
 const a=after.gatePolicy.r5Portfolio.scopedReadiness,b=after.gatePolicy.r5Portfolio.teacherBenefitClosure;
 const results={};const test=(name,value)=>{results[name]=!!value};
 const edges=x=>x.nodes.flatMap(n=>n.depends.map(d=>d+">"+n.id)).sort();
 const same=(x,y)=>JSON.stringify(x)===JSON.stringify(y);
 const keys=a.semantics.identityStages;
 const identity=Object.fromEntries(keys.deployment.map(k=>[k,"fixture:"+k]));
 function match(r,stage,expected=identity){return keys[stage].every(k=>r?.[k]===expected[k]&&typeof r[k]==="string"&&r[k].length>0)}
 function ready(node,{scopeClass="new",receipts=[],selected=[],excluded={},language="NOT_APPLICABLE",languageReason="unrelated",approvedSuccessor=false,equivalent=true,need="REQUIRED",actual=true}={}){
   const rule=a.stageRules[node];if(!rule||!["new","original","affected-successor"].includes(scopeClass))return false;
   if(scopeClass==="affected-successor"&&!approvedSuccessor)return false;
   let req=rule.all?rule.all.slice():[...(scopeClass==="original"?rule.original:rule.new)||[]];
   if(rule.select){if(selected.length<rule.minSelected||new Set(selected).size!==selected.length||selected.some(x=>!rule.select.includes(x))||rule.select.some(x=>!selected.includes(x)&&!excluded[x]))return false;req.push(...selected)}
   if(rule.languageRequired){if(language==="REQUIRED")req.push(...rule.languageRequired);else if(language!=="NOT_APPLICABLE"||!languageReason)return false;}
   if(rule.newEvidence&&scopeClass!=="original"&&!equivalent)return false;
   return [...new Set(req)].every(n=>receipts.some(r=>{
      const deployed=n.startsWith("M05")||n.startsWith("M04-Q")||n==="ER06Q"||(n==="ER05"&&node==="ER06Q");
      const expectedStatus=receiptType(n);
      if(r.node!==n)return false;
      if(!actual)return ["OPTIONAL","NOT_APPLICABLE"].includes(need)&&r.status==="DISPOSITION"&&!!r.reason&&match(r,"contract");
      return match(r,deployed?"deployment":"development")&&r.status===expectedStatus;
   }));
 }
 const receiptType=node=>node.startsWith("M05")?"DEPLOYMENT_PINNED":node.startsWith("M04-Q")||node==="ER06Q"?"QUALIFIED_EXACT_SCOPE":node==="ER05"?"PURPOSE_PORTFOLIO":["BR05","LR05"].includes(node)?"PORTFOLIO_DEVELOPMENT":"ACTUAL_DEVELOPMENT";
 const r=(node,extra={})=>({node,status:receiptType(node),...identity,...extra});
 test("49_nodes_74_edges_unchanged",after.nodes.length===49&&edges(after).length===74&&same(edges(before),edges(after))&&same(before.nodes.map(x=>x.id),after.nodes.map(x=>x.id)));
 test("original_gate_objects_unchanged",Object.keys(before.gatePolicy).filter(k=>k!=="r5Portfolio").every(k=>same(before.gatePolicy[k],after.gatePolicy[k])));
 test("11_scoped_completions_unchanged",after.frontier.completed.length===11&&same(before.frontier.completed,after.frontier.completed));
 test("candidate_inactive",after.activation.noNewExecution&&after.frontier.ready.length===0);
 test("BR05_basic_independent_of_relation",ready("BR05",{selected:["BR04A"],excluded:{BR04B:"not in basic contract"},receipts:[r("BR04A")]}));
 test("BR05_missing_applicable_blocks",!ready("BR05",{selected:["BR04A","BR04B"],receipts:[r("BR04A")]}));
 test("BR05_unknown_other_blocks",!ready("BR05",{selected:["BR04A"],receipts:[r("BR04A")]}));
 test("ER05_fallback_independent_of_diagnosis",ready("ER05",{selected:["ER04F"],excluded:{ER04T:"different purpose",ER04D:"different purpose"},receipts:[r("ER04F")]}));
 test("ER06Q_own_scope_only",ready("ER06Q",{receipts:[r("ER05")]}));
 test("ER06V_own_scope_only",ready("ER06V",{receipts:[r("ER06Q")]}));
 test("ER06V_missing_own_Q_blocks",!ready("ER06V",{receipts:[r("ER05")]}));
 test("new_B_M05_not_wait_legacy_B2",ready("M05-B",{receipts:[r("BR05")]}));
 test("original_B_still_requires_B2",!ready("M05-B",{scopeClass:"original",receipts:[r("BR05")]}));
 test("original_B_exact_B2_pass",ready("M05-B",{scopeClass:"original",receipts:[r("M04-B2")]}));
 test("new_B_missing_equivalent_dev_blocks",!ready("M05-B",{receipts:[r("BR05")],equivalent:false}));
 test("new_L_without_language_scope_ready",ready("M05-L",{receipts:[r("LR05")]}));
 test("new_L_language_required_blocks",!ready("M05-L",{language:"REQUIRED",receipts:[r("LR05")]}));
 test("new_L_language_required_pass",ready("M05-L",{language:"REQUIRED",receipts:[r("LR05"),r("M03-LA")]}));
 test("unknown_language_blocks",!ready("M05-L",{language:"UNRESOLVED",receipts:[r("LR05")]}));
 test("original_L_still_requires_both",!ready("M05-L",{scopeClass:"original",receipts:[r("M04-L2")]}));
 test("original_L_exact_both_pass",ready("M05-L",{scopeClass:"original",receipts:[r("M04-L2"),r("M03-LA")]}));
 test("affected_successor_unapproved_blocks",!ready("M05-B",{scopeClass:"affected-successor",receipts:[r("BR05")]}));
 test("affected_successor_approved_equivalent_pass",ready("M05-B",{scopeClass:"affected-successor",approvedSuccessor:true,receipts:[r("BR05")]}));
 test("stale_candidate_blocks",!ready("M04-QB",{receipts:[r("M05-B",{candidateDigest:"stale"})]}));
 test("other_scope_blocks",!ready("M06-L",{receipts:[r("M04-QL",{scopeId:"other"})]}));
 test("representation_not_required_before_M05",ready("M05-B",{receipts:[r("BR05",{runtimeRepresentationDigest:undefined})]}));
 test("representation_required_at_Q",!ready("M04-QB",{receipts:[r("M05-B",{runtimeRepresentationDigest:undefined})]}));
 test("optional_disposition_resolves_research",ready("ER05",{need:"OPTIONAL",actual:false,selected:["ER04F"],excluded:{ER04T:"different",ER04D:"different"},receipts:[r("ER04F",{status:"DISPOSITION",reason:"not needed"})]}));
 test("optional_disposition_cannot_qualify",!ready("ER06Q",{receipts:[r("ER05",{status:"DISPOSITION",reason:"not needed"})]}));
 test("ER06Q_service_representation_required",!ready("ER06Q",{receipts:[r("ER05",{runtimeRepresentationDigest:undefined})]}));
 test("ER06V_dev_receipt_not_qualification",!ready("ER06V",{receipts:[r("ER06Q",{status:"ACTUAL_DEVELOPMENT"})]}));
 test("B_adoption_dev_receipt_not_qualification",!ready("M06-B",{receipts:[r("M04-QB",{status:"ACTUAL_DEVELOPMENT"})]}));
 test("L_Q_unpinned_development_not_deployment",!ready("M04-QL",{receipts:[r("M05-L",{status:"ACTUAL_DEVELOPMENT"})]}));
 test("optional_E_Q_disposition_propagates_without_runtime",ready("ER06Q",{need:"OPTIONAL",actual:false,receipts:[r("ER05",{status:"DISPOSITION",reason:"not needed",runtimeRepresentationDigest:undefined})]}));
 test("optional_E_V_disposition_propagates_without_runtime",ready("ER06V",{need:"NOT_APPLICABLE",actual:false,receipts:[r("ER06Q",{status:"DISPOSITION",reason:"not needed",runtimeRepresentationDigest:undefined})]}));
 test("required_disposition_blocks",!ready("ER05",{actual:false,selected:["ER04F"],excluded:{ER04T:"different",ER04D:"different"},receipts:[r("ER04F",{status:"DISPOSITION",reason:"unapproved"})]}));
 const use=(x)=>x.mode==="shadow"?x.nativeGuard&&x.exact&&(x.status==="DEV_ONLY"||x.status==="QUALIFIED_EXACT_SCOPE")&&(x.external!==true||x.authorized):x.exact&&x.authorized&&x.status==="AUTHORIZED_ADOPTION";
 test("dev_shadow_no_adoption_dependency",use({mode:"shadow",nativeGuard:true,exact:true,status:"DEV_ONLY"}));
 test("dev_shadow_not_actual_adoption",!use({mode:"production",exact:true,authorized:true,status:"DEV_ONLY"}));
 test("unauthorized_external_shadow_blocks",!use({mode:"shadow",nativeGuard:true,exact:true,status:"DEV_ONLY",external:true,authorized:false}));
 const final=(registered,completed)=>registered.filter(x=>x.required).every(x=>completed.includes(x.id));
 test("aggregate_required_other_scope_blocks",!final([{id:"fallback",required:true},{id:"diagnosis",required:true}],["fallback"]));
 const fields=b.consumption, c=Object.fromEntries(fields.map(k=>[k,"fixture:"+k])), comp={...Object.fromEntries(b.comparison.map(k=>[k,"fixture:"+k])),benefitVerdict:"POSITIVE_ATTRIBUTABLE"};
 const utility=({consumed,required=false,claim=false,comparison,ownerScopeDecision=false,actual=c}={})=>{
   if(!consumed)return {state:"UNCONSUMED",closes:!required||ownerScopeDecision,claimAllowed:false};
   if(!fields.every(k=>actual[k]))return {state:"BLOCKED_REQUIRED_BENEFIT",closes:false,claimAllowed:false};
   const exact=comparison&&b.comparison.every(k=>comparison[k])&&b.comparison.filter(k=>fields.includes(k)).every(k=>comparison[k]===actual[k]);
   const benefit=exact&&comparison.benefitVerdict==="POSITIVE_ATTRIBUTABLE";
   const state=benefit?"DEMONSTRATED_BENEFIT":exact?"NO_DEMONSTRATED_BENEFIT":"CONSUMED_NOT_MEASURED";
   return {state,closes:(benefit||!required||ownerScopeDecision)&&(!claim||benefit),claimAllowed:!!benefit};
 };
 test("teacher_unconsumed_no_forced_experiment",utility({consumed:false}).closes);
 test("teacher_consumed_absolute_pass_no_benefit_claim",!utility({consumed:true,claim:true}).closes);
 test("teacher_required_unmeasured_blocks",!utility({consumed:true,required:true}).closes);
 test("teacher_unmeasured_nonrequired_no_claim",utility({consumed:true}).closes&&!utility({consumed:true}).claimAllowed);
 test("teacher_negative_no_claim",utility({consumed:true,comparison:{...comp,benefitVerdict:"NO_GAIN"}}).state==="NO_DEMONSTRATED_BENEFIT");
 test("teacher_negative_required_blocks",!utility({consumed:true,required:true,comparison:{...comp,benefitVerdict:"NO_GAIN"}}).closes);
 test("teacher_matched_benefit_closes",utility({consumed:true,required:true,claim:true,comparison:comp}).closes);
 test("teacher_stale_recipe_blocks_claim",!utility({consumed:true,claim:true,comparison:{...comp,actualRecipeDigest:"other"}}).closes);
 test("teacher_missing_actual_split_blocks",!utility({consumed:true,actual:{...c,actualTrainSplitDigest:""}}).closes);
 test("teacher_owner_scope_change_no_benefit_claim",utility({consumed:true,required:true,ownerScopeDecision:true}).closes&&!utility({consumed:true,required:true,ownerScopeDecision:true}).claimAllowed);
 test("teacher_release_no_student_back_edge",after.nodes.find(n=>n.id==="ER04T").depends.every(x=>["ER03D","ER03I"].includes(x)));
 return results;
}
const [prior,revised]=process.argv.slice(2);
if(!prior||!revised) throw Error('Supply prior and revised R5 JSON');
const results=check(JSON.parse(readFileSync(prior,'utf8')),JSON.parse(readFileSync(revised,'utf8')));
console.log(JSON.stringify(results,null,2));
if(Object.values(results).some(v=>!v))process.exitCode=1;
