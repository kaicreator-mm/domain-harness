import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {pathToFileURL} from 'node:url';import path from 'node:path';import {digest} from '../r52-dm2-compact/compact.mjs';
const [generator,out]=process.argv.slice(2),read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url))),sha=b=>createHash('sha256').update(b).digest('hex'),cnt=(o,k,n=1)=>o[k]=(o[k]??0)+n;
const {createDefaultRegistry,generateForRecipe}=await import(pathToFileURL(path.join(generator,'src/index.mjs')).href),registry=createDefaultRegistry();
const assessment=read('residual01-successor-assessment.json');assert.equal(assessment.total.spanMatched,421);assert.equal(assessment.confusion['IRRELEVANT->SUPPORT'],152);
const targets=[
 {error:'FALSE_SUPPORT',observed:152,source:'IRRELEVANT->SUPPORT',strategy:'GENERAL_CAUTION_FALSE_POSITIVE'},
 {error:'MISSED_OPPOSITION',observed:88,source:'OPPOSE->IRRELEVANT',strategy:'ROLE_BINDING_CONFUSION'},
 {error:'REVERSED_OPPOSITION',observed:38,source:'OPPOSE->SUPPORT',strategy:'SAME_SPAN_VS_CROSS_SPAN_POLARITY'},
 {error:'MISSED_CONFLICT',observed:11,source:'12 conflicts minus 1 retained',strategy:'SAME_SPAN_VS_CROSS_SPAN_POLARITY'},
 {error:'TYPED_TEXT_CONTRAST',observed:null,source:'Cross-domain engineering coverage, not causal attribution from polarity scores',strategy:'TEXT_TYPED_PARAM_CONFLICT'}
];
const selected=new Map();
for(const t of targets)for(const r of registry.resolveRecipes({modelErrorCategory:t.strategy})){if(!selected.has(r.id))selected.set(r.id,[]);selected.get(r.id).push(t.error)}
const prior=read('residual01-visible-model-inputs.json').rows;
const priorQ=new Set(prior.map(r=>r.modelInput.task.question.normalize('NFKC').trim().toLowerCase()));
const typed=(domain,t)=>digest([domain,t.request??t.requests??null]);
const priorT=new Set(prior.map(r=>typed(r.modelInput.domain,r.modelInput.task)));
const batches=[],visible=[],annotations=[],ledger=[],ids=new Set(),originalGroups=new Map(),groups=new Set(),questions=new Map(),requests=new Map(),labelCounts={},domainCounts={},holdCounts={},recipeCounts={},collisions={};
const add=(m,k,v)=>{if(!m.has(k))m.set(k,new Set());m.get(k).add(v)};
for(const [recipeId,errors] of selected){
 for(const difficulty of ['medium','hard']){
 const seed='r55-error-targeted-research-03::'+difficulty;
 const opt={recipeId,seed,difficulty,count:4,languages:['en','zh'],validate:true};
 const a=generateForRecipe(registry,opt),b=generateForRecipe(registry,opt);
 assert.deepEqual(a.visibleInputs,b.visibleInputs);assert.deepEqual(a.authorAnnotations,b.authorAnnotations);assert.deepEqual(a.contrastLedger,b.contrastLedger);
 const batchKey=digest([recipeId,seed,difficulty]).slice(0,16),map=new Map();
 for(const g of a.contrastLedger){
  const key=batchKey+':'+g.causalGroupId;assert(!groups.has(key));groups.add(key);map.set(g.causalGroupId,key);add(originalGroups,g.causalGroupId,key);
  ledger.push({...g,sourceCausalGroupId:g.causalGroupId,causalGroupId:key,groupingHints:{...g.groupingHints,formalSplitAssigned:null,crossSplitIsolationCertified:false},targetErrors:errors});
 }
 const am=new Map(a.authorAnnotations.map(x=>[x.visibleId,x]));
 for(const v of a.visibleInputs){
  const an=am.get(v.visibleId);assert(an&&map.has(an.causalGroupId)&&!ids.has(v.visibleId));ids.add(v.visibleId);
  const q=v.task.question.normalize('NFKC').trim().toLowerCase(),t=typed(an.domain,v.task);
  const group=map.get(an.causalGroupId);add(questions,q,group);add(requests,t,group);
  if(priorQ.has(q))cnt(collisions,'exactNormalizedQuestionWithIndependentPanel');
  if(priorT.has(t))cnt(collisions,'typedRequestWithIndependentPanel');
  cnt(domainCounts,an.domain);cnt(holdCounts,an.holdStatus);cnt(recipeCounts,recipeId);
  for(const c of an.atomicClaims)for(const l of c.polarityVector)cnt(labelCounts,l);
  visible.push({...v});annotations.push({...an,sourceCausalGroupId:an.causalGroupId,sourceParaphraseGroupId:an.paraphraseGroupId,causalGroupId:group,paraphraseGroupId:batchKey+':'+an.paraphraseGroupId,canonicalTaskDigest:digest(v.task),targetErrors:errors,fitEligible:false});
 }
 batches.push({recipeId,seed,difficulty,groups:a.contrastLedger.length,expressions:a.visibleInputs.length,exactReplay:true});
 }
}
assert.equal(visible.length,groups.size*4);assert.equal(annotations.length,visible.length);
const files={};fs.mkdirSync(out,{recursive:true});
for(const [n,o] of Object.entries({'visible-inputs.json':visible,'author-annotations.json':annotations,'contrast-ledger.json':ledger})){
 const b=Buffer.from(JSON.stringify(o,null,2)+'\n');fs.writeFileSync(path.join(out,n),b);files[n]={sha256:sha(b),bytes:b.length};
}
const receipt={schema:'dh-r55-targeted-generator-audit/v1',status:'RESEARCH_CANDIDATE_GENERATED_NOT_QUALIFIED',targets,batches,recipes:[...selected.keys()],groups:groups.size,expressions:visible.length,uniqueIds:ids.size,uniqueNormalizedQuestions:questions.size,uniqueTypedRequests:requests.size,duplicateRawGroupIds:[...originalGroups.values()].filter(s=>s.size>1).length,crossGroupQuestionClusters:[...questions.values()].filter(s=>s.size>1).length,crossGroupTypedRequestClusters:[...requests.values()].filter(s=>s.size>1).length,collisions,labelCounts,domainCounts,holdCounts,recipeCounts,files,fitAuthorized:false,admitted:0,formalSlotsAdded:0,limits:'Error categories map to existing recipes as hypotheses, not proof of correction. Generated candidate labels remain author labels. Batch-key namespace fixes local raw group identifier collisions, not latent mechanism overlap. Compare against previously read independent source-only panel only, no formal cross-split seal, no Dev/heldout access.'};
fs.writeFileSync(path.join(out,'receipt.json'),JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify(receipt));
