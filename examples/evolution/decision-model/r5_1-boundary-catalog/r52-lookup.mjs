// R5.2 current evidence view. Historical catalog/supplement remain immutable.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {lookup as historicalLookup} from './lookup.mjs';
const here=new URL('./',import.meta.url);
const pins={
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
 return {...data,sourcePins};
}
const noAdopt='NOT_AUTHORIZED';
export function lookup52(d,q){
 const {scope,recipe,families,stratum,shape}=q;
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
  return {scope,status:'ACTUAL_SOURCE_BUILD_CAL_DEV_REPLAY_METRIC_PARITY',panels,comparisons:d.relation.comparisons.filter(x=>stratum===undefined||x.split===stratum),targetRuntimeMatched:false,originalRawReceiptBytesVerified:0,qualification:'NOT_QUALIFIED',adoption:noAdopt,limits:['Node24 source build, not exact Node22 target; not product Q.']};
 }
 if(scope==='P07'){
  assert(families===undefined&&shape===undefined&&[undefined,'retention-proxy','shift'].includes(stratum),'proxy/shift only');
  const panels=d.feedback.panels.filter(x=>(recipe===undefined||x.route===recipe)&&(stratum===undefined||x.split===stratum));assert(panels.length,'no exact feedback panel');
  const assets=d.fit.assets.filter(a=>recipe===undefined||a.route===recipe).map(({reloadReference,...x})=>x);
  return {scope,status:'ACTUAL_SCOPED_FEEDBACK_UPDATE_EVALUATED_NEGATIVE_DECISION_UTILITY',collection:d.collection,assets,panels,comparisons:d.feedback.comparisons.filter(x=>stratum===undefined||x.split===stratum),originalLawRetention:'NOT_ESTABLISHED',formalD1_09:'NOT_COMPLETE',adoption:noAdopt,limits:['Synthetic feedback; retention proxy only; original mechanism and strong DM0 contextual control open.']};
 }
 return historicalLookup(d.catalog,d.supplement,q);
}
export function coverage52(d){
 const scoped={P02:'SUCCESSOR_RESEARCH_COMPLETE_NEGATIVE',P06:'SUCCESSOR_RESEARCH_COMPLETE_NEGATIVE',P07:'SCOPED_ACTUAL_UPDATE_NEGATIVE_FORMAL_RETENTION_OPEN'};
 return d.supplement.modeCoverage.map(m=>({...m,actualR52Evidence:m.historicalOrPendingGroups.map(g=>({group:g,status:scoped[g]})),aggregateClosure:false}));
}
export function gapReport(d){
 const modes=coverage52(d);
 return {schema:'dh-r52-dm1-current-evidence-gap/v1',status:'SCOPED_RESEARCH_CATALOG_READY_AGGREGATES_OPEN',sourcePins:d.sourcePins,counts:{originalModels:d.catalog.models.length,originalResearchPanels:96,resourcePairs:44,successorPanels:d.successor.panelCount,successorSDKTrajectories:d.successor.actualTrajectories,relationSDKCalls:d.relation.actualSDKCalls,feedbackCollection:d.collection.events,feedbackPostUpdate:d.feedback.actualPostUpdate,feedbackUpdates:2},modeCoverage:modes,frontier:[
 {id:'D1-03/04/05',closedEvidence:'16 recipe rows, 32 assets, original four-scope references and R5.2 successor/feedback receipts; no administrative custody gate',remaining:'Exact historical registered DP/TM and implementation/reference crosswalks; P07 original-law formal reference, same-scope strong DM0; do not count proxy as original.'},
 {id:'D1-F01..F08/D1-07',closedEvidence:'32 frozen assets, 96 research panels, 44 paired resource comparisons; successor 36 panels; actual negative outcomes',remaining:'Reconcile mandatory experiment rows and formal reference requirements; no aggregate completion inferred from counts.'},
 {id:'D1-08',closedEvidence:'Four optional routes reasoned NOT_VALIDATED; P02 native optimizer and Workshop simulator evidence available',remaining:'DP10/TM10 exact assisted route crosswalk; keep actual business witness separate.'},
 {id:'D1-09',closedEvidence:'Actual feedback update, matched replay, no update, 480 actual SDK heldout proxy/shift runs',remaining:'Original-law retention and frozen strong DM0 contextual comparator; formal predecessor D1-07.'},
 {id:'D1-10/11',closedEvidence:'Verified common core and existing technical domain transfer',remaining:'Complete actual novel-domain registered/frozen train/export/reload/workflow/heldout comparison through same pinned entry; no duplicate generator.'},
 {id:'Relation/M05-B',closedEvidence:'400 cal/dev SDK source-build replay, 4 metric panels match',remaining:'Exact target runtime verification; distinct product qualification.'},
 {id:'Workshop/M04-QB',closedEvidence:'Scoped simulator quality/compute PASS',remaining:'Actual authorized business witness or explicit Owner disposition; never substitute simulator.'}
 ],adoption:noAdopt,release:'NO'};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const d=loadEvidence(),[scope,recipe,families,stratum,shape]=process.argv.slice(2);
 const q=scope==='--gaps'?gapReport(d):scope==='--coverage'?coverage52(d):lookup52(d,{scope,recipe,families:families===undefined?undefined:Number(families),stratum,shape:shape===undefined?undefined:Number(shape)});
 console.log(JSON.stringify(q,null,2));
}
