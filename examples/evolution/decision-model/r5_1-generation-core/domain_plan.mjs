// Domain-engineering research plan, not a model selector or adoption gate.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {loadEvidence,feedbackEvidence} from '../r5_1-boundary-catalog/r52-lookup.mjs';
const read=(path,blob)=>{const b=readFileSync(new URL(path,import.meta.url));assert.equal(createHash('sha1').update(Buffer.concat([Buffer.from('blob '+b.length+'\0'),b])).digest('hex'),blob);return JSON.parse(b)};
const profiles={
 'tabular-outcome':{scope:'tabular-risk',objective:'binary-outcome',baseline:'Observed-outcome frequency / interaction logistic plus native expected-cost decision',need:'Decision depends on an observed binary outcome not fixed by native rules',source:'observed-outcome',boundary:'Only observed labels; no fabricated counterfactual failure labels',entry:'Existing registered batch; new outcome contract needs a source adapter'},
 'tabular-cost':{scope:'tabular-risk',objective:'cost-regression',baseline:'Native action costs / interaction model plus native optimizer',need:'Action-dependent expected costs on legal residual states',source:'legal-action-cost',boundary:'Explicit legal costs; no unavailable-action labels',entry:'domain_pack.py + generate.py + domain_fixture_evaluate.mjs (bounded normalized three-action cost only)'},
 'set-choice':{scope:'set-ranking',baseline:'Independent local scorer and explicit set aggregate; compare pointwise and ranking objectives',need:'Candidate context or relative order affects choice',source:'legal-candidate-cost',boundary:'Variable unordered set, eligibility guard; pairwise labels need a declared ranking objective',entry:'Existing registered set batch; novel set requires registered adapter'},
 'temporal-risk':{scope:'temporal-risk',baseline:'Latest observation, fixed causal summary, sliding-window predictor + native cost',need:'Identical latest state but different causal history changes decision',source:'causal-prefix-outcome',boundary:'No future observations; partition by trajectory/time family',entry:'Existing registered GRU/TCN batch; novel temporal adapter required'},
 'graph-choice':{scope:'topology-dependency',baseline:'Exact graph query, explicit two-hop aggregate and local scorer',need:'Multi-hop topology changes candidate action utility',source:'eligible-graph-candidate-cost',boundary:'Graph-family split, relabel/permutation checks; no arbitrary graph solver claim',entry:'Existing registered GNN batch; novel graph adapter required'},
 'bounded-quantity':{group:'P02',baseline:'Native inventory optimizer using matched forecast/statistical cost plus direct cost control',need:'Numeric prediction and legal finite quantity optimization',source:'demand-and-legal-cost',boundary:'Predictor + native finite minimization; not general coupled allocation',entry:'Existing P02 successor implementation; new contract and adapter required'},
 'evidence-choice':{group:'P06',baseline:'Finite belief DP / explicit evidence-cost policy',need:'Bounded sequential observations alter expected terminal cost',source:'authorized-evidence-transition',boundary:'Actual observation result must precede next decision; no hidden truth in projection',entry:'Existing P06 successor implementation; new contract and adapter required'},
 'feedback-update':{group:'P07',baseline:'Unchanged exact prior + equal-budget old-only replay + frozen strong DM0',need:'Actual selected-action feedback with support and identifiable update gain',source:'selected-action-observed-feedback',boundary:'No unobserved labels, forced exploration or proxy-as-old-law retention',entry:'Existing P07 scoped feedback collector/update; fresh exact conditional-law retention negative; v2 source insufficient; no repeat of existing scope'}
};
export function planDomain(input,evidence=loadEvidence()){
 assert(input&&typeof input==='object'&&!Array.isArray(input));
 assert.deepEqual(Object.keys(input).sort(),['scopeId','profile','inputModality','dm0','source','residualEvidence','nativeGuard'].sort());
 const {scopeId,profile,inputModality,dm0,source,residualEvidence,nativeGuard}=input;
 assert(typeof scopeId==='string'&&scopeId.length>0);
 assert(['STRUCTURED','NATURAL_LANGUAGE'].includes(inputModality));
 assert(['ADEQUATE','INADEQUATE','UNMEASURED'].includes(dm0));
 assert(['AUTHORIZED','MISSING','UNAUTHORIZED'].includes(source));
 assert(typeof residualEvidence==='boolean'&&typeof nativeGuard==='boolean');
 assert(Object.hasOwn(profiles,profile),'unsupported profile');
 const p=profiles[profile];
 const common={scopeId,profile,purpose:'RESEARCH_PLAN_ONLY',adoption:'NOT_AUTHORIZED',qualification:'NOT_QUALIFIED',selectedCandidate:null,modelChoice:'NO_AUTOMATIC_SELECTION'};
 const stop=(status,reason)=>({...common,status,reason,options:[],next:[]});
 if(inputModality!=='STRUCTURED')return stop('OUTSIDE_DM1','Natural-language intent/content belongs to DM2; project typed state first.');
 if(!nativeGuard)return stop('BLOCKED_NATIVE_GUARD','Native legality and effects must be implemented before model consumption.');
 if(dm0==='ADEQUATE')return stop('DM0_ONLY','Measured deterministic solution adequate; no learned fit justified.');
 if(dm0==='UNMEASURED'||!residualEvidence)return {...stop('BASELINE_FIRST','Demonstrate a residual decision gap before training.'),next:['Run matched native baseline on development cases',p.need],baseline:p.baseline};
 if(source!=='AUTHORIZED')return stop('BLOCKED_DATA_SOURCE','No authorized applicable training labels/transitions; do not invent or consume data.');
 const options=[];
 if(p.scope){
  const ms=evidence.catalog.models.filter(m=>m.scope===p.scope&&(!p.objective||m.objective===p.objective));
  for(const recipe of [...new Set(ms.map(m=>m.recipe))]){
   const rows=ms.filter(m=>m.recipe===recipe);assert.equal(rows.length,2);
   const a=rows[0];assert(rows.every(x=>x.route===a.route&&x.objective===a.objective));
   options.push({recipe,route:a.route,objective:a.objective,patterns:a.patterns,modes:a.modes,referenceScope:a.scopeId,
    // prior evidence is descriptive, never a candidate selector or adoption signal
    evidence:rows.map(m=>({families:m.families,candidateDigest:m.training.asset.sha256,panels:Object.entries(m.research).map(([stratum,v])=>({stratum,coveragePass:v.coveragePass,positiveUtility:v.positiveResearchUtility,relativeGain:v.vsFrozenStrongDM0.relative})),resourceStatus:evidence.supplement.resources.find(v=>v.scope===m.scope&&v.recipe===m.recipe&&v.families===m.families)?.resourceStatus??'NOT_ESTABLISHED'})),
    status:'HYPOTHESIS_FOR_NEW_SCOPE_NOT_QUALIFIED'});
  }
 }else if(p.group==='P07'){
  options.push({route:'warm-start-logistic',objective:'selected-action-feedback-BCE',modes:['TM06','TM09'],evidence:{collection:evidence.feedback.actualCollection,postUpdate:evidence.feedback.actualPostUpdate,positiveUtility:evidence.feedbackControl.positiveUtilityCount,...feedbackEvidence(evidence)},status:'SCOPED_NEGATIVE_RESEARCH_SOURCE_STOP_RETAINED'});
 }else{
  const kind=p.group==='P02'?'inventory-quantity':'evidence-choice';
  for(const route of [...new Set(evidence.successor.results.filter(x=>x.kind===kind&&x.mode==='MODEL').map(x=>x.route))]){
   const panels=evidence.successor.results.filter(x=>x.kind===kind&&x.route===route);assert.equal(panels.length,3);
   options.push({route,referenceScope:kind,evidence:panels.map(x=>({stratum:x.stratum,candidateDigest:x.candidateDigest,coveragePass:x.panelPass,positiveUtility:x.positiveLossUtility,expectedGain:x.expectedGain})),status:'HYPOTHESIS_FROM_DISTINCT_SYNTHETIC_SUCCESSOR'});
  }
 }
 assert(options.length>0);
 if(p.group==='P07')return {...common,status:'BOUNDED_RESEARCH_PLAN',hypothesis:p.need,baseline:p.baseline,dataContract:p.source,boundary:p.boundary,entry:p.entry,options,next:['Preserve completed negative research and v2 NOT_ESTIMABLE stop','Do not repeat existing fit, proxy, seed or budget','Assess genuinely new authorized observation mechanism only if justified','Freeze new source support and minimum class/family thresholds before collection','Stop NOT_ESTIMABLE if floors fail; no forced exploration','No automatic candidate selection or adoption'],limits:['New scope requires evidence of new source value; no repeat of existing scope.','No product Q or external authority.']};
 return {...common,status:'BOUNDED_RESEARCH_PLAN',hypothesis:p.need,baseline:p.baseline,dataContract:p.source,boundary:p.boundary,entry:p.entry,options,
  next:['Register immutable task, decision-time visibility, native mask, costs, and source authority',
   'Measure strong DM0 and simpler learning control on matched development cases',
   'Freeze family partitions, recipe, budget, metrics and comparator before heldout; separate product Q',
   'Fit only justified recipes; export/reload and ordinary SDK Workflow with native executor',
   'Compare expected and realized loss, coverage/ASK, hard constraints, calibration, family intervals and resource bounds',
   'Stop on negative result or adequate DM0; document limitations; no heldout tuning or automatic promotion'],
  limits:['Prior study outcomes are scope-specific; cannot justify candidate selection on new heldout.','Existing registered training dispatcher accepts pinned historical sources; novel structures need explicit scope adapter.','No external provider, teacher, adoption or product Q authority.']};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const input=JSON.parse(readFileSync(process.argv[2]));console.log(JSON.stringify(planDomain(input),null,2));
}
