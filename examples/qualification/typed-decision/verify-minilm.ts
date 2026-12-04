import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {fileURLToPath} from 'node:url';
import {InteractionElement,TypedDecisionElement} from '@kaicreator/domain-harness';
import type {ExecutionFlowSnapshot,TypedDecisionAdapter,TypedDecisionProjection,TypedDecisionResult} from '@kaicreator/domain-harness';
import {CliDecisionAdapter} from '@kaicreator/dh-ext-model';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {runCatalogReasoning} from '../../native-domain-app/combined/catalog-reasoning.js';
import type {CatalogDecisionObservation} from '../../native-domain-app/combined/catalog-reasoning.js';
import {decisionFeedback,evidenceDigest} from '../source-evidence/decision-feedback.js';
import type {DecisionEvidence} from '../source-evidence/decision-feedback.js';
const python=process.env.DH_ML_PYTHON,modelDir=process.env.DH_MINILM_DIR,sourceHead=process.env.DH_SOURCE_HEAD;
assert.ok(python&&modelDir&&sourceHead&&/^[a-f0-9]{40}$/u.test(sourceHead));
const pins=Object.fromEntries((await readFile(modelDir+'/SHA256SUMS','utf8')).trim().split('\n').map(line=>{
  const [hash,name]=line.trim().split(/\s+/u);assert.ok(hash&&name&&/^[a-f0-9]{64}$/u.test(hash));return [name,hash];
}));
const manifest={model:'cross-encoder/nli-MiniLM2-L6-H768',upstreamRevision:'b95119ce93d3e065de6214e38cd4a97b0f2f2c6d',
  pins,runnerSha256:evidenceDigest(await readFile(fileURLToPath(new URL('./minilm_runner.py',import.meta.url)),'utf8')),threshold:{entailment:0.5,margin:0.1}};
const cli=new CliDecisionAdapter({id:'minilm-nli-onnx-cpu',revision:evidenceDigest(manifest),executable:python,
  args:[fileURLToPath(new URL('./minilm_runner.py',import.meta.url)),modelDir,JSON.stringify(pins)],limits:{requestBytes:8192,responseBytes:16384,timeoutMs:20000}});
const env=await openCatalogDemo();
let calls=0;
const projected:TypedDecisionProjection[]=[],returned:TypedDecisionResult[]=[],facts:unknown[]=[];
const adapter:TypedDecisionAdapter={id:cli.id,revision:cli.revision,limits:cli.limits,async infer(p,signal){
  calls++;projected.push(structuredClone(p));facts.push(env.database.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? AND isbn=?',['shop-a',demoRevision,demoIsbn],2));
  const value=await cli.infer(p,signal);returned.push(value);return value;
}};
const results=[];
try{
  for(const mode of ['native','missing','semantic','other'] as const){
    const before=calls;
    let flow:ExecutionFlowSnapshot|undefined,observation:CatalogDecisionObservation|undefined;
    const outcome=await runCatalogReasoning(env.catalog,{isbn:demoIsbn,revision:demoRevision,budgetCents:4000,...(mode==='missing'?{}:{quantity:2})},{
      typedDecision:new TypedDecisionElement(adapter),previewIntent:mode==='native'?'preview':mode==='other'?'Please place an order for the books, do not show me a quote.':'Could you tell me what the total would cost?',topology:'fixed',
      current:()=>true,packagePin:sourceHead,observeDecision:v=>{observation=v;},executionFlow:v=>{flow=v;},
      interaction:new InteractionElement({onPrompt:(p,i)=>{assert.equal(i.submit({intentId:p.intentId,revision:p.revision,decisionKey:p.decisionKey,action:'submit',values:{quantity:3}}).accepted,true);}})
    });
    assert.ok(flow);
    const count=calls-before;assert.equal(count,mode==='semantic'||mode==='other'?1:0);
    if(mode==='native'||mode==='semantic')assert.equal(outcome.status,'COMPLETE');
    if(mode==='missing'||mode==='other')assert.equal(outcome.status,'ASK');
    if(outcome.status==='COMPLETE'){assert.equal(outcome.value.final.totalCents,3600);assert.equal(outcome.value.final.quantity,3);}
    assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
    let evidence:DecisionEvidence|undefined;
    if(count){
      assert.ok(observation&&projected.at(-1)&&returned.at(-1)&&facts.at(-1));
      evidence={sourceHead,modelId:cli.id,modelRevision:cli.revision,runId:observation.runId,observation,projection:projected.at(-1)!,returned:returned.at(-1)!,facts:facts.at(-1),flow,
        terminal:{status:outcome.status,...(outcome.status==='COMPLETE'?{}:{reason:outcome.reason.code})}};
      assert.equal(decisionFeedback(evidence).label,'UNLABELED');
    }
    results.push({mode,actualCalls:count,status:outcome.status,...(outcome.status==='COMPLETE'?{totalCents:outcome.value.final.totalCents}:{reason:outcome.reason.code}),
      ...(evidence?{evidence,feedback:decisionFeedback(evidence)}:{})});
  }
  const report={status:'MINILM_NLI_ACTUAL_BUSINESS_PASS_SCOPED',sourceHead,manifest,modelId:cli.id,modelRevision:cli.revision,results,effects:0};
  if(process.env.DH_MINILM_EVIDENCE_OUT)await writeFile(process.env.DH_MINILM_EVIDENCE_OUT,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({status:report.status,modelRevision:cli.revision,results:results.map(r=>({mode:r.mode,status:r.status,calls:r.actualCalls,choice:r.feedback?.choice})),effects:0}));
}finally{await env.close();}
