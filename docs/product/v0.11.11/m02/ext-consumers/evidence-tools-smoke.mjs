import assert from 'node:assert/strict';
import {mkdtemp,rm} from 'node:fs/promises';import {join} from 'node:path';import {tmpdir} from 'node:os';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';import {EvolutionLifecycle} from './lifecycle.mjs';
import {EvolutionEvidenceTools,evaluateTechnicalPanel,partitionExposedPanel} from './evidence-tools.mjs';
const ok=value=>({status:'COMPLETE',value});
const sources=[{id:'technical-observations',revision:'1',documents:[{id:'new-need',kind:'growth',tokens:['new','need','counter']},{id:'bad-result',kind:'repair',tokens:['wrong','result','counter']}]},{id:'technical-notes',revision:'2',documents:[{id:'growth-note',kind:'growth',tokens:['new','need','note']},{id:'repair-note',kind:'repair',tokens:['wrong','result','note']}]}];
const rules=[{id:'growth-rule',when:[{field:'signal',values:['new']}],then:{opportunity:'growth',requiredKind:'growth'}},{id:'repair-rule',when:[{field:'signal',values:['wrong']}],then:{opportunity:'repair',requiredKind:'repair'}}];
const tools=new EvolutionEvidenceTools({sources,rules});assert.throws(()=>new EvolutionEvidenceTools({sources,rules:[...rules,{id:'overlap',when:[{field:'signal',values:['new']}],then:{opportunity:'repair',requiredKind:'repair'}}]}),/EVOLUTION_RULE_CONFLICT/);
const dir=await mkdtemp(join(tmpdir(),'dh-m02-evidence-tools-'));let current=true,providerCalls=0;
const currentSource=(id,rev,ref)=>current&&sources.some(s=>s.id===id&&s.revision===rev)&&/^[a-f0-9]{64}$/.test(ref);
const lifecycle=new EvolutionLifecycle({assetDirectory:join(dir,'assets'),feedbackDirectory:join(dir,'feedback'),rootContract:'technical-opportunity/v1',current:()=>true,admitScope:()=>false});
const panel=[{id:'g1',group:'g',expected:'growth',input:{tokens:['new','need'],facts:{signal:'new'}}},{id:'r1',group:'r',expected:'repair',input:{tokens:['wrong','result'],facts:{signal:'wrong'}}},{id:'n1',group:'n',expected:'none',input:{tokens:['unseen'],facts:{signal:'other'}}},{id:'n2',group:'n',expected:'none',input:{tokens:['new'],facts:{}}}];
const classify=input=>{const r=tools.read(input,currentSource);if(r.status!=='COMPLETE')return 'none';const a=tools.analyze(r.value);return a.status==='COMPLETE'?a.value.opportunity:'none';};
const verify=op=>ok(op.support.length>0&&op.support.every(s=>currentSource(s.sourceId,s.revision,s.contentRef)&&s.kind===op.opportunity));
try{
 const growth=await lifecycle.prepare({kind:'growth',scopeRef:'exposed-fixture',revision:'1',input:panel[0].input,read:i=>tools.read(i,currentSource),analyze:o=>tools.analyze(o),verify});
 const repair=await lifecycle.prepare({kind:'repair',scopeRef:'exposed-fixture',revision:'1',input:panel[1].input,read:i=>tools.read(i,currentSource),analyze:o=>tools.analyze(o),verify});
 for(const [r,k] of [[growth,'growth'],[repair,'repair']]){assert.equal(r.status,'COMPLETE',JSON.stringify(r));assert.equal(r.value.opportunity.opportunity,k);assert.equal(r.value.evidence.lineage.length,2);assert.equal(r.value.opportunity.support.length,2);}
 const denied=await lifecycle.stage(growth.value,()=>{providerCalls++;throw Error('unexpected provider');});assert.equal(denied.status,'UNKNOWN');assert.equal(providerCalls,0);
 const missing=tools.read(panel[2].input,currentSource);assert.equal(missing.status,'ASK');
 const unsupported=tools.analyze(tools.read({tokens:['new'],facts:{signal:'wrong'}},currentSource).value);assert.equal(unsupported.status,'ASK');
 assert.equal(tools.analyze(tools.read(panel[3].input,currentSource).value).status,'ASK');
 const evalResult=await new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0}).run(root=>root.invokeOutcome(()=>evaluateTechnicalPanel(panel,classify)));assert.equal(evalResult.status,'COMPLETE');assert.equal(evalResult.value.metrics.count,4);assert.equal(evalResult.value.metrics.accuracy,1);
 const wrong=evaluateTechnicalPanel(panel,()=> 'growth');assert.equal(wrong.value.metrics.accuracy,.25);
 const bad=evaluateTechnicalPanel(panel,()=> 'foreign');assert.equal(bad.status,'FAILED');
 const rows=Array.from({length:48},(_,i)=>({id:'exposed-'+i,group:'family-'+Math.floor(i/2),value:i}));const split=partitionExposedPanel(rows);const groups=Object.values(split).map(v=>new Set(v.map(x=>x.group)));assert.equal(Object.values(split).flat().length,48);assert(groups.every((g,i)=>groups.every((h,j)=>i===j||[...g].every(x=>!h.has(x)))));
 current=false;const stale=tools.read(panel[0].input,currentSource);assert.equal(stale.status,'UNKNOWN');
 console.log(JSON.stringify({status:'ACTUAL_PUBLIC_RULE_KNOWLEDGE_EVALUATION_TECHNICAL_PASS',growth:{support:growth.value.opportunity.support,lineage:growth.value.evidence.lineage.length},repair:{support:repair.value.opportunity.support,lineage:repair.value.evidence.lineage.length},ruleConflict:'REJECTED',missing:missing.status,unsupported:unsupported.status,stale:stale.status,metrics:evalResult.value,wrongAccuracy:wrong.value.metrics.accuracy,invalidLabel:bad.status,split:Object.fromEntries(Object.entries(split).map(([k,v])=>[k,{rows:v.length,families:new Set(v.map(x=>x.group)).size}])),providerCalls,oracle:'NOT_ADMITTED',businessCandidate:false,qualification:false}));
}finally{await rm(dir,{recursive:true,force:true});}
