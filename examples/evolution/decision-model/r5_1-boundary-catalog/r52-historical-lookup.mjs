// R5.2 current evidence view. Historical catalog/supplement remain immutable.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {lookup as historicalLookup} from './lookup.mjs';
const here=new URL('./',import.meta.url);
const pins={
 originalLawRetention:['../r52-p07-original-law/summary.json','1eda6d1d031cb72ec66d900a1d51f00b1ee6bd78'],
 feedbackControl:['../r52-p07-control/frozen-control-summary.json','acfa6222e26f2b223cdae746d7ab7fbb7b3dba64'],
 relationNode22:['../r52-relation-node22/parity.json','4297de40c5c904ead4de6c0ab5420f132d649f09'],
 crosswalk:['../r52-mode-crosswalk.json','1e2af0d4cc3fb708338609591946053c9b4045cc'],
 transferOriginal:['../r5_1-generation-transfer/r52-results/summary.json','c36b1e5b122ba2f72002a23dbc3849eeabffaee8'],
 transferNode22:['../r5_1-generation-transfer/r52-node22-results/summary.json','2bffc68abd6bbb70356960f1d823bf8949d14b90'],
 transferParity:['../r5_1-generation-transfer/r52-node22-results/parity-statistics.json','1be886eec952219d3462b544be4373df24b92840'],
 transferResources:['../r5_1-generation-transfer/r52-node22-results/resource-summary.json','fe1e4ce381d5f0109d5133b2eee19b145111c41e'],
 transferControl:['../r5_1-generation-transfer/r52-node22-results/fitted-pressure-control.json','91d193d1a0530359e187416d0bda2226e957dd67'],
 catalog:['catalog.json','59a896284f34d19de35bfcefe9c00162f4095731'],
 supplement:['supplement.json','f532776dc5689a95434cb70089a5d812628239f0'],
 successor:['../r5_2-p02-p06-successor/evaluation-summary.json','ca7be358ccad0e7ca23ba2539d1c5e80c78b5c63'],
 execution:['../r5_2-p02-p06-successor/execution.json','950fa762bbfb50d6a3895442a0968c5a717e731a'],
 relation:['../r5_2-relation-development/evaluation-summary.json','8aa769793916617b2c1ac337c1ba27a4f113d6c3'],
 feedback:['../r5_2-p07-feedback/summary.json','27babab2e50fa62384ed558465ba6bf72a81ecf3'],
 collection:['../r5_2-p07-feedback/collection-receipt.json','59be4682bdf19bb9d898b396d7f2e6773055fb49'],
 fit:['../r5_2-p07-feedback/fit-receipt.json','1205834228f60023c69285f4d893eb6fdeabc485'],
 p1:['../r5_1-d1-08-gap-disposition.json','8aef0dd8cb7772b2a9767332bfc713442cac6aaf']
};
const hash=(algo,b)=>createHash(algo).update(b).digest('hex');
const gitBlob=b=>hash('sha1',Buffer.concat([Buffer.from('blob '+b.length+'\0'),b]));
const group=k=>k==='inventory-quantity'?'P02':k==='evidence-choice'?'P06':null;
const key=(...a)=>a.join('|');
const unique=(a,f)=>new Set(a.map(f)).size===a.length;
export function loadEvidence(base=here){
 const data={},sourcePins={};
 for(const [k,[path,blob]] of Object.entries(pins)){
  const b=readFileSync(new URL(path,base));assert.equal(gitBlob(b),blob,'source blob mismatch '+k);
  data[k]=JSON.parse(b);sourcePins[k]={path,blob,sha256:hash('sha256',b)};
 }
 const {catalog:c,supplement:s,successor:r,execution:e,relation:l,feedback:f,collection:o,fit:t}=data;
 assert.equal(c.models.length,32);assert.equal(c.historical.length,12);assert.equal(s.resources.reduce((n,x)=>n+x.shapes.length,0),44);
 assert.equal(r.referenceSha256,e.manifestSha256);assert.equal(r.actualTrajectories,11280);assert.equal(r.panelCount,36);assert.equal(r.results.length,36);assert.equal(e.total,11280);
 assert(unique(r.results,x=>key(x.kind,x.stratum,x.route)));assert(unique(e.panels,x=>key(x.kind,x.stratum,x.route)));
 for(const v of r.results){
  const g=group(v.kind);assert(g);const h=c.historical.find(x=>x.group===g&&x.route===v.route);assert(h,'unregistered historical route');
  assert.equal(v.candidateDigest,h.candidateDigest,'historical candidate identity');
  const x=e.panels.find(x=>key(x.kind,x.stratum,x.route)===key(v.kind,v.stratum,v.route));assert(x);
  assert.equal(x.candidateDigest,v.candidateDigest);assert.equal(x.receiptSha256,v.rawReceiptSha256);assert.equal(x.records,v.records);
  assert(['base-law','range-shift','mechanism-shift'].includes(v.stratum));assert.equal(v.families,16);assert.equal(v.records,g==='P02'?80:640);
  const ctrl=r.results.find(x=>x.kind===v.kind&&x.stratum===v.stratum&&x.route===v.strongDM0);assert(ctrl&&ctrl.mode!=='MODEL');
  assert(Math.abs(ctrl.expectedMean-v.expectedMean-v.expectedGain)<1e-9);
 }
 assert.equal(r.results.filter(x=>x.mode==='MODEL').length,24);assert.equal(r.results.filter(x=>x.mode==='MODEL'&&x.panelPass).length,8);assert.equal(r.results.filter(x=>x.positiveLossUtility).length,0);
 assert.equal(l.actualSDKCalls,400);assert.equal(l.historicalPanelsMatched,4);assert.equal(l.targetRuntimeMatched,false);assert.equal(l.originalRawReceiptBytesVerified,0);assert.equal(l.panels.length,4);
 assert(unique(l.panels,x=>key(x.route,x.split)));assert(l.panels.every(x=>x.historicalMetricsMatched&&x.metrics.scenarioCount===50&&x.metrics.panelPass));
 for(const v of l.panels){const old=s.relation.panels?.find(x=>x.route===v.route&&x.split===v.split);if(old)assert.equal(old.candidateDigest,v.candidateDigest);}
 assert.equal(o.manifestSha256,f.manifestSha256);assert.equal(t.manifestSha256,f.manifestSha256);assert.equal(f.fitReceiptSha256,sourcePins.fit.sha256);assert.equal(o.consumedFeedbackSha256,t.consumedFeedbackSha256);
 assert.equal(o.events,240);assert.equal(o.observed,47);assert.equal(o.excluded,193);assert.equal(o.contributingFamilies,25);assert.equal(t.oldRows,224);assert.equal(t.feedbackRows,47);assert.equal(t.priorActionReplay,240);
 assert.equal(t.assets.length,3);assert(unique(t.assets,x=>x.sha256));assert.equal(t.assets.find(x=>x.route==='unchanged').sha256,o.priorCandidateDigest);
 assert.equal(f.actualCollection,240);assert.equal(f.actualPostUpdate,480);assert.equal(f.originalLawRetention,'NOT_ESTABLISHED');assert.equal(f.formalD1_09,'NOT_COMPLETE');assert.equal(f.panels.length,6);assert(unique(f.panels,x=>key(x.split,x.route)));assert(f.panels.every(x=>x.coverage===1&&x.runs===80));assert(f.comparisons.filter(x=>x.split==='shift').every(x=>x.positiveUtility===false));
 const a=data.transferOriginal,b=data.transferNode22,t0=data.transferParity,res=data.transferResources,fc=data.transferControl;
 assert.equal(t0.oldSummarySha256,sourcePins.transferOriginal.sha256);assert.equal(t0.newSummarySha256,sourcePins.transferNode22.sha256);
 assert.deepEqual(a.commonIdentity,b.commonIdentity);assert.deepEqual(a.fitReceipts,b.fitReceipts);
 assert.equal(a.actualSDKCalls,1040);assert.equal(b.actualSDKCalls,1360);assert.equal(t0.exactSemanticOverlap,1040);assert.equal(t0.newComparatorCalls,320);
 assert.equal(b.runtime.node,'v22.12.0');assert.equal(t0.pairedBootstrap.positiveUtilityCount,0);assert.equal(t0.pairedBootstrap.comparisons.length,6);
 assert.equal(b.selection.fittedPressureSha256,sourcePins.transferControl.sha256);assert.equal(fc.trainSha256,b.fitReceipts[2].dataSha256);assert(t0.controlParity.every(x=>x.sameAction===80&&x.meanExpectedDifference===0));
 assert.equal(res.routes.length,6);assert.equal(res.actualCalls,1560);assert.equal(res.measuredCalls,1440);
 for(const v of res.routes){assert.equal(v.actionParity,260);assert.equal(v.nodeBinarySha256,b.runtime.nodeBinarySha256);assert(v.p95Ms>=v.p50Ms&&v.p50Ms>=0&&v.peakRssKiB>0);if(v.modelCandidate)assert(b.fitReceipts.some(f=>f.candidateDigest===v.modelCandidate&&f.configSha256===v.configSha256));}
 const fc0=data.feedbackControl,rc=data.relationNode22,cw=data.crosswalk;
 assert.equal(fc0.referenceManifestSha256,f.manifestSha256);assert.equal(fc0.priorSummarySha256,sourcePins.feedback.sha256);assert.equal(fc0.actualNewWorkflowCalls,160);assert.equal(fc0.reusedModelWorkflowCalls,480);assert.equal(fc0.independentPolicyChecks,160);assert.equal(fc0.positiveUtilityCount,0);assert.equal(fc0.comparisons.length,6);assert.equal(fc0.originalLawRetention,'NOT_ESTABLISHED');assert.equal(fc0.formalD1_09,'NOT_COMPLETE');
 for(const v of fc0.comparisons){const m=f.panels.find(x=>x.route===v.route&&x.split===v.split),p=fc0.panels.find(x=>x.split===v.split);assert(m&&p);assert.equal(v.modelExpectedLoss,m.expectedLoss);assert.equal(v.controlExpectedLoss,p.expectedLoss);}
 assert.equal(rc.oldEvaluationSha256,sourcePins.relation.sha256);assert.equal(rc.actualSDKCalls,400);assert.equal(rc.semanticParity,400);assert.equal(rc.exactHistoricalNodeBinaryMatched,true);assert.equal(rc.exactHistoricalSDKPackageRepresentationVerified,false);
 assert.equal(cw.referenceSha256,r.referenceSha256);assert.equal(cw.registeredRecipes,16);assert.equal(cw.modelRows,32);assert.equal(cw.successorTrajectories,11280);assert.equal(cw.assisted.independentOptimizerChecks,480);assert.equal(cw.evidenceChoice.actualReadStepsRechecked,9280);
 const ol=data.originalLawRetention;
 assert.equal(ol.actualCalls,320);assert.equal(ol.lawVerification.legalMonitorLabels,224);assert(ol.lawVerification.maxExpectedLossDelta<=1e-12);assert.equal(ol.freshFamilies,16);assert.equal(ol.freshRows,80);assert.equal(ol.panels.length,4);assert.equal(ol.comparisons.length,3);assert.equal(ol.pointRetentionAgainstBoth,true);assert.equal(ol.statisticalCostRetentionAgainstBoth,false);assert.equal(ol.originalPrivateFamilyDistribution,'NOT_ESTABLISHED');
 return {...data,sourcePins};
}
const noAdopt='NOT_AUTHORIZED';
export function lookup52(d,q){
 const {scope,recipe,families,stratum,shape}=q;
 if(scope==='r5.2.dm1.queue-allocation/v1'){
  assert(families===undefined&&shape===undefined&&[undefined,'dev','original','range','mechanism'].includes(stratum),'exact queue split only; family size encoded in route');
  const b=d.transferNode22,panels=b.summary.filter(x=>x.scope===scope&&(recipe===undefined||x.route===recipe)&&(stratum===undefined||x.split===stratum));assert(panels.length,'no exact queue route/panel');
  const resources=d.transferResources.routes.filter(x=>x.scope===scope&&(recipe===undefined||x.route===recipe)&&(stratum===undefined||x.split===stratum));
  return {scope,status:'ACTUAL_SCOPED_QUEUE_TRANSFER_NODE22_NEGATIVE_UTILITY',panels,resources,comparisons:d.transferParity.pairedBootstrap.comparisons.filter(x=>(recipe===undefined||x.route===recipe)&&(stratum===undefined||x.split===stratum)),fitReceipts:b.fitReceipts.filter(x=>x.scopeId===scope&&(recipe===undefined||recipe==='queue'+x.families)),adoption:noAdopt,qualification:'NOT_QUALIFIED',formalD1_11:'NOT_COMPLETE',limits:d.transferParity.limits};
 }
 if(scope==='generation'){
  const q=historicalLookup(d.catalog,d.supplement,{scope,recipe,families,stratum,shape});
  return {...q,r52Transfer:{status:'ACTUAL_SCOPED_TWO_DOMAIN_TRANSFER_NODE22_REPLAY',generatedFits:3,commonIdentity:d.transferNode22.commonIdentity,fitReceipts:d.transferNode22.fitReceipts,actualNode22Calls:1360,exactSemanticOverlap:1040,resourceCalls:1560,formalD1_11:'NOT_COMPLETE',oldLawRetention:'NOT_ESTABLISHED',qualification:'NOT_QUALIFIED',adoption:noAdopt,limits:d.transferParity.limits}};
 }
 if(scope==='P02'||scope==='P06'){
  assert(families===undefined&&shape===undefined,'no measured family-size/shape filter for successor');
  assert([undefined,'base-law','range-shift','mechanism-shift'].includes(stratum),'invalid successor stratum');
  const history=historicalLookup(d.catalog,d.supplement,{scope,recipe});
  const panels=d.successor.results.filter(x=>group(x.kind)===scope&&(recipe===undefined||x.route===recipe)&&(stratum===undefined||x.stratum===stratum));
  assert(panels.length,'no exact successor panel');
  return {scope,status:'DISTINCT_SYNTHETIC_SUCCESSOR_RESEARCH_COMPLETE_NEGATIVE_LOSS_UTILITY',adoption:noAdopt,history:{...history,blockers:[],status:'HISTORICAL_REPRODUCTION_ORIGINAL_RAW_UNVERIFIED'},referenceSha256:d.successor.referenceSha256,panels,originalFrozenResearch:'NOT_RUN',originalRawReceiptVerification:scope==='P02'?'0/14':'0/10',limits:[d.successor.scope,'No product Q; no isolated resource utility claim.']};
 }
 if(scope==='r5.dm1.relation-candidate/v1'){
  assert(families===undefined&&shape===undefined&&[undefined,'cal','dev'].includes(stratum),'cal/dev only');
  const panels=d.relation.panels.filter(x=>(recipe===undefined||x.route===recipe)&&(stratum===undefined||x.split===stratum));assert(panels.length,'no exact relation panel');
  return {scope,status:'ACTUAL_SOURCE_BUILD_CAL_DEV_REPLAY_METRIC_PARITY',panels,comparisons:d.relation.comparisons.filter(x=>stratum===undefined||x.split===stratum),targetRuntimeMatched:false,originalRawReceiptBytesVerified:0,node22Replay:d.relationNode22,qualification:'NOT_QUALIFIED',adoption:noAdopt,limits:['Node22 binary matched; full historical SDK package identity unverified; not product Q.']};
 }
 if(scope==='P07'&&stratum==='original-law-fresh'){
  assert(families===undefined&&shape===undefined,'fresh conditional law only');const v=d.originalLawRetention,panels=v.panels.filter(x=>recipe===undefined||x.route===recipe);assert(panels.length,'no exact original-law panel');return {scope,status:v.status,panels,comparisons:v.comparisons.filter(x=>recipe===undefined||recipe==='feedback'||recipe===x.base),pointRetentionAgainstBoth:v.pointRetentionAgainstBoth,statisticalCostRetentionAgainstBoth:v.statisticalCostRetentionAgainstBoth,originalPrivateFamilyDistribution:v.originalPrivateFamilyDistribution,formalD1_09:'NOT_COMPLETE',adoption:noAdopt,limits:v.limits};
 }
 if(scope==='P07'){
  assert(families===undefined&&shape===undefined&&[undefined,'retention-proxy','shift'].includes(stratum),'proxy/shift only');
  const panels=d.feedback.panels.filter(x=>(recipe===undefined||x.route===recipe)&&(stratum===undefined||x.split===stratum));assert(panels.length,'no exact feedback panel');
  const assets=d.fit.assets.filter(a=>recipe===undefined||a.route===recipe).map(({reloadReference,...x})=>x);
  return {scope,status:'ACTUAL_SCOPED_FEEDBACK_UPDATE_EVALUATED_NEGATIVE_DECISION_UTILITY',collection:d.collection,assets,panels,comparisons:d.feedback.comparisons.filter(x=>stratum===undefined||x.split===stratum),originalLawRetention:'NOT_ESTABLISHED',formalD1_09:'NOT_COMPLETE',adoption:noAdopt,contextualStrongDM0:{status:d.feedbackControl.status,panels:d.feedbackControl.panels.filter(x=>stratum===undefined||x.split===stratum),comparisons:d.feedbackControl.comparisons.filter(x=>(recipe===undefined||x.route===recipe)&&(stratum===undefined||x.split===stratum)),actualNewWorkflowCalls:160},freshOriginalLawRetention:{status:d.originalLawRetention.status,stratum:'original-law-fresh',actualCalls:320,pointRetention:d.originalLawRetention.pointRetentionAgainstBoth,statisticalRetention:d.originalLawRetention.statisticalCostRetentionAgainstBoth},limits:['Synthetic feedback; historical strong DM0 evaluated on same proxy/shift; separate fresh exact conditional law retention yielded negative statistical retention, not original private distribution.']};
 }
 return historicalLookup(d.catalog,d.supplement,q);
}
export function coverage52(d){
 const scoped={P02:'SUCCESSOR_RESEARCH_COMPLETE_NEGATIVE',P06:'SUCCESSOR_RESEARCH_COMPLETE_NEGATIVE',P07:'SCOPED_ACTUAL_UPDATE_AND_FRESH_EXACT_LAW_RETENTION_NEGATIVE_AGGREGATE_OPEN'};
 return d.supplement.modeCoverage.map(m=>({...m,actualR52Evidence:m.historicalOrPendingGroups.map(g=>({group:g,status:scoped[g]})),aggregateClosure:false}));
}
export function gapReport(d){
 const modes=coverage52(d);
 return {schema:'dh-r52-dm1-current-evidence-gap/v1',status:'SCOPED_RESEARCH_CATALOG_READY_AGGREGATES_OPEN',sourcePins:d.sourcePins,counts:{originalModels:d.catalog.models.length,originalResearchPanels:96,resourcePairs:44,successorPanels:d.successor.panelCount,successorSDKTrajectories:d.successor.actualTrajectories,relationSDKCalls:d.relation.actualSDKCalls,feedbackCollection:d.collection.events,feedbackPostUpdate:d.feedback.actualPostUpdate,feedbackUpdates:2,feedbackContextualControlCalls:160,feedbackOriginalLawRetentionCalls:320,relationNode22Calls:400,exactModeRows:20,scopedTransferGeneratedFits:3,transferNode22Calls:1360,transferResourceCalls:1560},modeCoverage:modes,frontier:[
 {id:'D1-03/04/05',closedEvidence:'16 recipe rows, 32 assets, original four-scope references and R5.2 successor/feedback receipts; no administrative custody gate',remaining:'Exact historical mode crosswalk completed; P07 exact original conditional law verified on 224 train labels, fresh frozen retention reference executed; private family distribution and formal scope reconciliation separate.'},
 {id:'D1-F01..F08/D1-07',closedEvidence:'32 frozen assets, 96 research panels, 44 paired resource comparisons; successor 36 panels; actual negative outcomes',remaining:'Exact mode and recipe rows mapped; reconcile formal reference requirements and actual evidence scope; no aggregate completion inferred from counts.'},
 {id:'D1-08',closedEvidence:'Four optional routes reasoned NOT_VALIDATED; P02 native optimizer and Workshop simulator evidence available',remaining:'Bounded inventory assisted crosswalk complete; general solver capability not inferred; keep original actual business witness separate.'},
 {id:'D1-09',closedEvidence:'Actual feedback update, matched replay, no update, 480 actual SDK heldout proxy/shift runs',remaining:'Fresh exact conditional law retention on 16 new families executed, point gate passes but statistical retention fails; preserve negative result, no more proxy sweep. Formal predecessor D1-07 and original private distribution/contract reconciliation remain.'},
 {id:'D1-10/11',closedEvidence:'Actual two-domain common-core transfer, 3 generated fits, 1040 exact Node24/22 semantic matches, 320 new comparator calls, six process resource profiles',remaining:'Formal scope reconciliation and transfer-specific original-law requirements remain; P07 separate fresh exact law retention complete negative; scoped queue reference already executed, do not repeat. No product Q or historical exact SDK qualification.'},
 {id:'Relation/M05-B',closedEvidence:'400 Node24 and 400 Node22 cal/dev SDK source-build executions; 400 semantic matches and 4 historical metric panels',remaining:'Exact historical full SDK package representation and distinct product qualification.'},
 {id:'Workshop/M04-QB',closedEvidence:'Scoped simulator quality/compute PASS',remaining:'Actual authorized business witness or explicit Owner disposition; never substitute simulator.'}
 ],adoption:noAdopt,release:'NO'};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const d=loadEvidence(),[scope,recipe,families,stratum,shape]=process.argv.slice(2);
 const q=scope==='--gaps'?gapReport(d):scope==='--coverage'?coverage52(d):lookup52(d,{scope,recipe,families:families===undefined?undefined:Number(families),stratum,shape:shape===undefined?undefined:Number(shape)});
 console.log(JSON.stringify(q,null,2));
}
