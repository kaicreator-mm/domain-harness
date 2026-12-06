// Active R5.2 consumer projection. The historical entry is preserved byte-for-byte.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {loadEvidence as loadHistoricalEvidence,lookup52 as lookupHistorical52,coverage52 as coverageHistorical52,gapReport as gapHistoricalReport} from './r52-historical-lookup.mjs';
export {loadHistoricalEvidence,lookupHistorical52,coverageHistorical52,gapHistoricalReport};
const here=new URL('./',import.meta.url);
const pins={
 acceptance:['r52-m114-d1-12-acceptance.json','d01e770c6dd62f3332bc5be23c9501de4ffc0bd7'],
 closure:['r52-m110-owner-approved-research-closure.json','1acf56a67b5408530ef7b416f40d1d8b0c38deb9'],
 families:['r52-m110-family-reconciliation.json','6c8946c37081e76b0f04fe0609bd403c59d3e4a1'],
 modes:['r52-m110-mode-feedback-reconciliation.json','d202f594301b719562d968d3d26d47590afb6fa6'],
 transfer:['r52-m110-transfer-reconciliation.json','c337f8b73d7e08bb7cf966776c37216cb6128df5'],
 feedbackV2:['../r52-p07-prospective/collection-execution.json','5c9b5c8dcfcb23d22d643ec9cf2ba3f4d3a2e96f'],
 relationTarget:['../r52-relation-node22/m106-exact-target-summary.json','58786c6c9d83d64ddca4b5fdab18ed518e82f79d'],
 transferLaw:['../r5_1-generation-transfer/r52-original-law-results/reconciliation.json','cae9af72f3e116babee94bf21319670b619add5f']
};
const COMPLETE='COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY';
const D1_12='COMPLETE_SCOPED_INDEPENDENT_RESEARCH_ACCEPTANCE';
const hash=(algo,b)=>createHash(algo).update(b).digest('hex');
const blob=b=>hash('sha1',Buffer.concat([Buffer.from('blob '+b.length+'\0'),b]));
const approvedNodes=['D1-03','D1-04','D1-05',...Array.from({length:8},(_,i)=>'D1-F0'+(i+1)),'D1-07','D1-08','D1-09','D1-10','D1-11'];
export function loadEvidence(base=here){
 const h=loadHistoricalEvidence(base),current={},sourcePins={...h.sourcePins};
 for(const [id,[path,expected]] of Object.entries(pins)){
  const bytes=readFileSync(new URL(path,base));assert.equal(blob(bytes),expected,'source blob mismatch '+id);
  current[id]=JSON.parse(bytes);sourcePins[id]={path,blob:expected,sha256:hash('sha256',bytes)};
 }
 const {closure:c,families:f,modes:m,transfer:t,feedbackV2:v,relationTarget:r,transferLaw:l}=current;
 assert.equal(c.ownerAuthorization.approvalComment,7463935550);assert.equal(c.status,'IMPLEMENTER_SCOPED_RESEARCH_DELIVERY_READY_INDEPENDENT_D1_12_PENDING');
 assert.deepEqual(c.nodeReconciliation.map(n=>n.id),approvedNodes);assert(c.nodeReconciliation.every(n=>n.status===COMPLETE));
 for(const id of ['families','modes','transfer']){assert.equal(c.parts[id].blob,sourcePins[id].blob);assert.equal(c.parts[id].checks,current[id].checks.length);assert.equal(current[id].sourceHead,c.sourceHead);assert.equal(current[id].ownerApprovalComment,c.ownerAuthorization.approvalComment)}
 assert.deepEqual(c.completion,{previous:22,new:16,overall:38,dm1:32,total:68,dm1Total:36,staticEdges:116,next:'D1-12'});
 assert.equal(f.totals.models,32);assert.equal(f.totals.panels,96);assert.equal(f.totals.resourcePairs,44);
 assert.equal(m.modeCoverage.length,20);assert.equal(new Set(m.modeCoverage.map(x=>x.id)).size,20);
 assert.deepEqual(m.modeCoverage.filter(x=>x.disposition==='OPTIONAL_NOT_VALIDATED').map(x=>x.id).sort(),['TM04','TM07','TM08']);
 assert.equal(m.feedback.observed,h.collection.observed);assert.equal(m.feedback.retention,h.originalLawRetention.actualCalls);assert.equal(m.feedback.statisticalRetention,false);
 assert.equal(v.status,'ACTUAL_COLLECTION_NOT_ESTIMABLE_STOPPED_AS_REGISTERED');assert.equal(v.decision,'STOP_NOT_ESTIMABLE_NO_BUDGET_OR_SEED_CHANGE');
 assert.equal(v.actualEvents,m.feedback.v2.collection);assert.equal(v.observed,m.feedback.v2.observed);assert.equal(v.contributingFamilies,m.feedback.v2.families);assert.deepEqual(v.labels,m.feedback.v2.labels);
 assert(v.observed<v.minimum.observed&&v.contributingFamilies<v.minimum.families&&Math.min(...v.labels)<v.minimum.eachLabel);assert.equal(v.formalFit,0);assert.equal(v.evaluationCalls,0);
 assert.deepEqual(t.transfer.fits,l.fits);assert.deepEqual(t.transfer.commonCore,l.sharedHistoricalCore);assert.deepEqual(l.sharedHistoricalCore,h.transferOriginal.commonIdentity);
 assert.equal(l.reusedActualFits,3);assert.equal(l.reusedReloadRows,1016);assert.equal(l.oldReference.newCommonSDKCalls,80);assert.equal(l.oldReference.semanticParity,80);assert.equal(l.oldReference.positiveUtility,false);assert(t.transfer.queueComparisons.every(x=>x.positiveUtility===false));
 assert.equal(r.targetMatch,true);assert.equal(r.calls,400);assert.equal(r.panels.length,4);assert(r.panels.every(x=>x.metricsMatched));assert.equal(r.qualification,'NOT_QUALIFIED');assert.equal(r.heldoutAccess,false);
 const a=current.acceptance;assert.equal(a.status,D1_12);assert.equal(a.independentAcceptance.comment,7464705180);assert.equal(a.independentAcceptance.verdict,'ACCEPT_SCOPED');assert.deepEqual([a.independentAcceptance.P0,a.independentAcceptance.P1,a.independentAcceptance.P2],[0,0,0]);assert.equal(a.closureBlob,sourcePins.closure.blob);assert.equal(a.ownerApprovalComment,c.ownerAuthorization.approvalComment);assert.equal(a.completion.overall,c.completion.overall+1);assert.equal(a.completion.dm1,c.completion.dm1+1);assert.equal(a.boundaries.adoption,'NOT_AUTHORIZED');assert.equal(a.boundaries.release,'NO');
 return {...h,current,sourcePins};
}
const boundary={qualification:'NOT_QUALIFIED',adoption:'NOT_AUTHORIZED',release:'NO',originalBusinessWitness:'BLOCKED_UNCHANGED',D1_12};
const closureView=d=>({status:COMPLETE,ownerApprovalComment:d.current.closure.ownerAuthorization.approvalComment,closureBlob:d.sourcePins.closure.blob,independentReviewComment:d.current.acceptance.independentAcceptance.comment,acceptanceBlob:d.sourcePins.acceptance.blob,D1_12});
export function feedbackEvidence(d){
 const o=d.originalLawRetention,v=d.current.feedbackV2;
 return {formalD1_09:COMPLETE,closure:closureView(d),originalLawRetention:'FRESH_EXACT_CONDITIONAL_LAW_STATISTICAL_RETENTION_NEGATIVE',originalPrivateFamilyDistribution:o.originalPrivateFamilyDistribution,pointRetentionAgainstBoth:o.pointRetentionAgainstBoth,statisticalCostRetentionAgainstBoth:o.statisticalCostRetentionAgainstBoth,actualRetentionCalls:o.actualCalls,prospectiveV2:{status:'NOT_ESTIMABLE',decision:v.decision,actualEvents:v.actualEvents,observed:v.observed,contributingFamilies:v.contributingFamilies,labels:v.labels,minimum:v.minimum,formalFit:v.formalFit,evaluationCalls:v.evaluationCalls},...boundary};
}
function transferView(d){
 const t=d.current.transferLaw;
 return {formalD1_11:COMPLETE,closure:closureView(d),oldLawRetention:'FRESH_EXACT_CONDITIONAL_LAW_COMMON_CONSUMER_NEGATIVE_UTILITY',originalPrivateFamilyDistribution:d.originalLawRetention.originalPrivateFamilyDistribution,commonCore:t.sharedHistoricalCore,actualFits:t.reusedActualFits,reloadRows:t.reusedReloadRows,oldReference:t.oldReference,queueReference:t.queueReference,queueComparisons:d.current.transfer.transfer.queueComparisons,...boundary};
}
export function lookup52(d,q){
 const old=lookupHistorical52(d,q);
 if(q.scope==='P07')return {...old,historicalStage:{formalD1_09:old.formalD1_09,originalLawRetention:old.originalLawRetention??'NOT_ESTABLISHED'},...feedbackEvidence(d)};
 if(q.scope==='generation')return {...old,r52Transfer:{...old.r52Transfer,historicalStage:{formalD1_11:old.r52Transfer.formalD1_11,oldLawRetention:old.r52Transfer.oldLawRetention},...transferView(d)}};
 if(q.scope==='r5.2.dm1.queue-allocation/v1')return {...old,historicalStage:{formalD1_11:old.formalD1_11},...transferView(d)};
 if(q.scope==='r5.dm1.relation-candidate/v1'){
  const r=d.current.relationTarget;
  return {...old,status:r.status,historicalSourceBuild:{status:old.status,targetRuntimeMatched:old.targetRuntimeMatched,panels:old.panels},targetRuntimeMatched:r.targetMatch,exactTarget:{...r,panels:r.panels.filter(p=>(q.recipe===undefined||p.route===q.recipe)&&(q.stratum===undefined||p.split===q.stratum)),comparisons:r.comparisons.filter(p=>q.stratum===undefined||p.split===q.stratum)},...boundary};
 }
 return old;
}
export function coverage52(d){
 const old=coverageHistorical52(d);
 return d.current.modes.modeCoverage.map(m=>{
  const h=old.find(x=>x.id===m.id);assert(h);
  const optional=m.disposition==='OPTIONAL_NOT_VALIDATED';
  return {...h,...m,historicalAggregateClosure:h.aggregateClosure,historicalR52Evidence:h.actualR52Evidence,actualR52Evidence:h.actualR52Evidence.map(e=>({...e,status:e.group==='P07'?'SCOPED_ACTUAL_UPDATE_AND_FRESH_EXACT_LAW_RETENTION_NEGATIVE_COMPLETE':e.status})),aggregateClosure:!optional,dispositionResolved:true,experimentallyValidated:optional?false:undefined,closure:closureView(d),...boundary};
 });
}
export function gapReport(d){
 const h=gapHistoricalReport(d),c=d.current.closure;
 return {...h,status:'SCOPED_DM1_RESEARCH_INDEPENDENTLY_ACCEPTED',closure:closureView(d),completion:d.current.acceptance.completion,historicalCompletion:c.completion,counts:{...h.counts,feedbackV2Collection:d.current.feedbackV2.actualEvents,feedbackV2Observed:d.current.feedbackV2.observed,oldLawCommonConsumerCalls:d.current.transferLaw.oldReference.newCommonSDKCalls,relationExactTargetCalls:d.current.relationTarget.calls},modeCoverage:coverage52(d),historicalFrontier:h.frontier,frontier:[
 ...c.nodeReconciliation.map(n=>({id:n.id,status:n.status,closedEvidence:n.boundary,remaining:null})),
 {id:'D1-12',status:D1_12,closedEvidence:'Independent scoped acceptance #1856/7464705180; P0/P1/P2=0.',remaining:null},
 {id:'Relation/M05-B',status:'EXACT_TARGET_CAL_DEV_BRIDGE_PASS_PRODUCT_Q_PENDING',remaining:'Separate product qualification; realized cal worse and dev tied.'},
 {id:'Workshop/M04-QB',status:'ORIGINAL_BUSINESS_WITNESS_BLOCKED',remaining:'Actual authorized business witness or explicit Owner disposition; no simulator substitution.'}
 ],...boundary};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const d=loadEvidence(),[scope,recipe,families,stratum,shape]=process.argv.slice(2);
 console.log(JSON.stringify(scope==='--gaps'?gapReport(d):scope==='--coverage'?coverage52(d):lookup52(d,{scope,recipe,families:families===undefined?undefined:Number(families),stratum,shape:shape===undefined?undefined:Number(shape)}),null,2));
}
