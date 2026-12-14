// Exact row-to-asset-to-research reconciliation, and assisted / evidence-read semantic verification.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import * as model from './r5-dm1-models.mjs';
const root=process.argv[2],study=join(root,'study'),read=p=>JSON.parse(readFileSync(p)),sha=x=>createHash('sha256').update(x).digest('hex');
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>sha(canon(x)),git=b=>sha1(Buffer.concat([Buffer.from('blob '+b.length+'\0'),b])),sha1=b=>createHash('sha1').update(b).digest('hex');
const pins={
 reg:['r5_1-d1-03-scope-registration.json','81663a8986e597ec36aa9d762a9cd673d73b68f5'],
 recon:['r5_1-scoped-family-evidence-reconciliation.json','de7cf54a672dbcabc699300cccb8cb4a002d18db'],
 cat:['r5_1-boundary-catalog/catalog.json','59a896284f34d19de35bfcefe9c00162f4095731'],
 sup:['r5_1-boundary-catalog/supplement.json','f532776dc5689a95434cb70089a5d812628239f0'],
 lock:['r5_1-p02-p06-bridge-lock.json','5eba6dbef0b8345c47cfecab47e9e765bc2cce90'],
 eval:['study/evaluation-summary.json','ca7be358ccad0e7ca23ba2539d1c5e80c78b5c63'],
 exec:['study/execution.json','950fa762bbfb50d6a3895442a0968c5a717e731a'],
 p07:['p07/summary.json','27babab2e50fa62384ed558465ba6bf72a81ecf3'],
 fit:['p07/fit-receipt.json','1205834228f60023c69285f4d893eb6fdeabc485'],
 collect:['p07/collection-receipt.json','59be4682bdf19bb9d898b396d7f2e6773055fb49']
};
const d={},sourcePins={};for(const [k,[p,b]] of Object.entries(pins)){const a=readFileSync(join(root,p));assert.equal(git(a),b,p);d[k]=JSON.parse(a);sourcePins[k]={blob:b,sha256:sha(a)}}
const rows=d.reg.scopes.flatMap(s=>s.experimentDetails),matches=[];
assert.equal(rows.length,16);assert.equal(d.recon.rows.length,32);assert.equal(d.cat.models.length,32);
for(const row of rows)for(const families of [24,48]){
 const e=d.recon.rows.filter(x=>x.experimentRowId===row.experimentRowId&&x.families===families);assert.equal(e.length,1);const v=e[0];
 for(const k of ['scopeId','recipeDigest','coverageRowDigest','contractDigest','registrationDigest','familyNode','decisionPatternIds','trainingModeIds'])assert.deepEqual(v[k],row[k],k);
 const c=d.cat.models.filter(x=>x.scopeId===v.scopeId&&x.recipe===v.experimentRowId&&x.families===families);assert.equal(c.length,1);const m=c[0];
 assert.equal(m.recipeDigest,v.recipeDigest);assert.equal(m.coverageRowDigest,v.coverageRowDigest);assert.deepEqual(m.training.asset,v.asset);assert.deepEqual(m.training.receipt,v.trainingReceipt);assert.equal(m.training.consumedDigest,v.actualTrainConsumptionDigest);assert.equal(m.training.rows,v.trainRows);assert.equal(m.dev.candidateDigest,v.asset.sha256);
 assert.deepEqual(m.patterns,row.decisionPatternIds);assert.deepEqual(m.modes,row.trainingModeIds);
 for(const p of v.panels){const q=m.research[p.stratum];assert.equal(q.assetDigest,v.asset.sha256);assert.equal(q.research.n,p.n);assert.equal(q.checks.count,p.workflowCalls);assert.equal(q.checks.effects,0);assert.equal(q.checks.illegal,0);assert.equal(q.coveragePass,p.coveragePass);assert.equal(q.positiveResearchUtility,p.utilityPass);assert.equal(q.research.expectedLoss,p.expectedLoss);assert.equal(q.research.realizedLoss,p.realizedLoss)}
 const resources=d.sup.resources.filter(x=>x.scope===m.scope&&x.recipe===m.recipe&&x.families===families);assert.equal(resources.length,1);assert.equal(resources[0].shapes.length,v.resourcePairs);
 matches.push({scope:v.scopeId,recipe:v.experimentRowId,families,route:v.route,familyNode:v.familyNode,patterns:v.decisionPatternIds,modes:v.trainingModeIds,recipeDigest:v.recipeDigest,coverageRowDigest:v.coverageRowDigest,candidateDigest:v.asset.sha256,consumption:v.actualTrainConsumptionDigest,reference:v.referenceSealDigest,research:v.independentResearch,panels:v.panels,resourcePairs:v.resourcePairs});
}
assert.equal(matches.reduce((n,x)=>n+x.panels.length,0),96);assert.equal(matches.reduce((n,x)=>n+x.resourcePairs,0),44);
const a=read(join(root,'r5-dm1-br04a-candidates.json')),b=read(join(root,'r5-dm1-br04b-candidates.json'));
assert.equal(sha(readFileSync(join(root,'r5-dm1-models.mjs'))),a.modelSourceSha256);assert.equal(a.modelSourceSha256,b.modelSourceSha256);
const simsrc=readFileSync(join(root,'r5-br03-simulator.mjs'),'utf8'),sim=await import('data:text/javascript;base64,'+Buffer.from(simsrc.slice(simsrc.indexOf('function canonical('),simsrc.indexOf('export {generate'))+'\nexport {legal,step,nativeAction};').toString('base64'));
const manifest=read(join(study,'manifest.json')),refSha=sha(readFileSync(join(study,'manifest.json')));assert.equal(refSha,d.eval.referenceSha256);assert.equal(refSha,d.exec.manifestSha256);
const historical=[],assisted=[],readPanels=[],seen=new Set();
for(const p of d.eval.results){
 const g=p.kind==='inventory-quantity'?'P02':'P06',scope=d.lock.scopes.find(s=>s.group===g),route=scope.routes.find(r=>r.route===p.route);assert(route);assert.equal(route.candidateDigest,p.candidateDigest);
 const e=d.exec.panels.find(x=>x.kind===p.kind&&x.stratum===p.stratum&&x.route===p.route);assert(e);assert.equal(e.receiptSha256,p.rawReceiptSha256);
 const raw=readFileSync(join(study,'receipts',e.path));assert.equal(sha(raw),p.rawReceiptSha256);const v=JSON.parse(raw);assert.equal(v.referenceDigest,refSha);assert.equal(v.candidateDigest,route.candidateDigest);
 const man=manifest.panels.find(x=>x.kind===p.kind&&x.stratum===p.stratum);const dir=join(study,p.stratum,'heldout',p.kind,'independent-test');
 const ib=readFileSync(join(dir,'inputs.json')),rb=readFileSync(join(dir,'references.json'));assert.equal(sha(ib),man.inputsSha256);assert.equal(sha(rb),man.referencesSha256);
 const inputs=new Map(JSON.parse(ib).map(z=>[z.id,z])),refs=new Map(JSON.parse(rb).map(z=>[z.id,z]));
 const asset=[...a.scopes,...b.scopes].find(z=>z.kind===p.kind).assets.find(z=>z.route===p.route);
 if(asset){assert.equal(digest(asset.asset),route.candidateDigest)}
 let modelSteps=0,forced=0,reads=0,terminal=0,optimized=0;
 for(const z of v.records){
  assert(!seen.has(z.runRef));seen.add(z.runRef);
  const i=inputs.get(z.id),ref=refs.get(z.id);assert(i&&ref);
  let state=i.visible;
  const world=ref.worldPanel?ref.worldPanel.find(w=>w.id===z.worldId):{hidden:ref.observedOutcome};assert(world);
  for(const [k,step] of z.steps.entries()){
   assert.equal(step.stateId,digest(state));const mask=sim.legal(p.kind,state);assert(mask.includes(step.action)&&step.nativeGuardVerified);
   if(step.origin==='MODEL'){
    assert(asset&&mask.length>1);modelSteps++;assert.equal(model.choose(asset.asset,state).action,step.action);
    if(asset.route.startsWith('demand-')){
     // Independently recompute the finite legal-action minimization from the model and empirical residuals.
     const pred=20*model.predict(asset.asset.model,model.base(p.kind,state)),res=asset.asset.residuals;
     const costs=Object.fromEntries(mask.map(a=>[a,a==='ASK'?8:res.reduce((s,r)=>{const q=Number(a.slice(1)),dem=Math.max(0,pred+r);return s+state.unit*q+3*Math.max(dem-state.stock-q,0)+Math.max(state.stock+q-dem,0)},0)/res.length]));
     const winner=mask.slice().sort((a,b)=>costs[a]-costs[b]||(a<b?-1:a>b?1:0))[0];
     assert.equal(winner,step.action);optimized++;
    }
   }else if(step.origin==='NATIVE_FORCED'){assert.equal(mask.length,1);forced++}else assert.equal(step.origin,'DM0');
   const out=sim.step({kind:p.kind,hidden:world.hidden},state,step.action);assert.equal(out.effects,0);
   if(out.status==='OBSERVED'){assert.equal(out.state.observations[step.action],step.observedAfterAction);assert(step.actualToolReceiptRef);reads++;state=out.state}
   else {assert.equal(k,z.steps.length-1);assert.equal(out.status,z.status);assert.equal(out.loss,z.loss);terminal++;state=out.state}
  }
  assert.equal(sim.legal(p.kind,state).length,0);
 }
 assert.equal(terminal,p.records);const record={group:g,scopeId:scope.scopeId,route:p.route,stratum:p.stratum,candidateDigest:p.candidateDigest,receiptSha256:p.rawReceiptSha256,trajectories:terminal,modelSteps,forced,reads,optimized,quality:p.panelPass,positiveUtility:p.positiveLossUtility};
 historical.push(record);if(p.route.startsWith('demand-'))assisted.push(record);if(g==='P06')readPanels.push(record);
}
assert.equal(seen.size,11280);assert.equal(assisted.length,6);assert.equal(assisted.reduce((n,x)=>n+x.trajectories,0),480);assert.equal(readPanels.reduce((n,x)=>n+x.trajectories,0),9600);
assert.equal(d.fit.consumedFeedbackSha256,d.collect.consumedFeedbackSha256);assert.equal(d.p07.fitReceiptSha256,sourcePins.fit.sha256);assert.equal(d.p07.actualPostUpdate,480);assert.equal(d.collect.events,240);
const modes=d.sup.modeCoverage.map(m=>{
 const recipes=rows.filter(r=>r.decisionPatternIds.includes(m.id)||r.trainingModeIds.includes(m.id)).map(r=>r.experimentRowId).sort();
 assert.deepEqual(recipes,m.independentRecipeRows.slice().sort());
 return {id:m.id,registeredRecipes:recipes,originalModelRows:matches.filter(r=>r.patterns.includes(m.id)||r.modes.includes(m.id)).length,
 currentEvidence:m.historicalOrPendingGroups.map(g=>g==='P07'?{group:g,status:'SCOPED_ACTUAL_UPDATE_FORMAL_RETENTION_OPEN',collection:240,postUpdate:480}: {group:g,status:'DISTINCT_SUCCESSOR_ACTUAL_NEGATIVE',panels:historical.filter(x=>x.group===g&&(m.id==='DP10'||m.id==='TM10'?x.route.startsWith('demand-'):true)).length}),
 disposition:['TM04','TM07','TM08'].includes(m.id)?'CONDITIONAL_NOT_VALIDATED':m.id==='DP10'||m.id==='TM10'?'BOUNDED_QUANTITY_OPTIMIZER_ACTUAL_NOT_GENERAL_SOLVER_OR_WORKSHOP':m.id==='TM06'||m.id==='TM09'?'SCOPED_ACTUAL_UPDATE_FORMAL_OPEN':'SCOPED_EVIDENCE_MAPPED',aggregateClosure:false};
});
assert.equal(modes.length,20);
const result={status:'ACTUAL_EXACT_MODE_CROSSWALK_AND_NATIVE_SEMANTIC_RECHECK',sourcePins,referenceSha256:refSha,registeredRecipes:16,modelRows:32,researchPanels:96,resourcePairs:44,successorTrajectories:seen.size,assisted:{panels:assisted.length,trajectories:480,independentOptimizerChecks:assisted.reduce((n,x)=>n+x.optimized,0),positiveUtility:0,scope:'finite inventory quantity selection; not general combinatorial solver or original Workshop'},evidenceChoice:{panels:readPanels.length,trajectories:9600,actualReadStepsRechecked:readPanels.reduce((n,x)=>n+x.reads,0)},modes,matches,successorPanels:historical,limits:['No new Workflow executions or training in this crosswalk; verify existing actual receipts and recompute semantics only.','P07 original-law retention and formal strong DM0 remain open; no product Q.','DP10/TM10 bounded inventory composition does not replace Workshop actual business witness.','No aggregate closure inferred.']};
const out=JSON.stringify(result,null,2)+'\n';writeFileSync(join(root,'r52-mode-crosswalk.json'),out);console.log(JSON.stringify({status:result.status,registeredRecipes:16,modelRows:32,researchPanels:96,resourcePairs:44,successorTrajectories:11280,assisted:result.assisted,evidenceChoice:result.evidenceChoice,modeRows:modes.length,sha256:sha(out)}));
