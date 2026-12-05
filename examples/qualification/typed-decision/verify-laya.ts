import assert from 'node:assert/strict';
import {InteractionElement,TypedDecisionElement} from '@kaicreator/domain-harness';
import type {ExecutionFlowSnapshot,TypedDecisionAdapter,TypedDecisionProjection,TypedDecisionResult} from '@kaicreator/domain-harness';
import {CliDecisionAdapter} from '@kaicreator/dh-ext-model';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {decisionFeedback} from '../source-evidence/decision-feedback.js';
import type {DecisionEvidence} from '../source-evidence/decision-feedback.js';
import type {CatalogDecisionObservation} from '../../native-domain-app/combined/catalog-reasoning.js';
import {runCatalogReasoning} from '../../native-domain-app/combined/catalog-reasoning.js';

const path=process.env.DH_LAYA_RUNNER_DIR;
if(!path||!/^\/tmp\/dh119-typed\.[A-Za-z0-9]+$/u.test(path))throw Error('HOST_RUNNER_REQUIRED');
const source='/home/cc/.cache/domain-harness/e08-laya-smoke-d271d56';
const python='/home/cc/.cache/mt-pruning/r29-k64-qlora-feas-v1/venv/bin/python';
const checkpoints=[
  {id:'laya-original',path:source+'/model',hash:'9d628fd971b700382ac6f65920a86f149777b2e748e0c955fb3b19695aa8f204'},
  {id:'laya-r2',path:source+'/contrast-pilot-r2/pilot-output',hash:'cbf2cd20d573c7e61e5d379caab0b4ecc714735e5f8473a985a5913ee4794f8d'}
];
const sourceHead=process.env.DH_SOURCE_HEAD;
if(!sourceHead||!/^([a-f0-9]{40})$/u.test(sourceHead))throw Error('SOURCE_HEAD_REQUIRED');
const env=await openCatalogDemo();
const results=[];
try{
  for(const m of checkpoints){
    // Trusted fixed remote launch; lock and GPU admission checked again for each actual run.
    // Remote timeout is separate from the SDK local SSH-child deadline.
    const remote='set -e; exec 9>'+source+'/../v100-smoke.lock; flock -n 9; test -z "$(nvidia-smi --query-compute-apps=pid --format=csv,noheader)"; '+
      'export PYTHONPATH='+source+'/trainer-update-control/vendor-fixed HF_HOME='+source+'/hf-cache HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 USE_TF=0 CUDA_VISIBLE_DEVICES=0; '+
      'timeout -k 2s 35s '+python+' '+path+'/laya_runner.py '+m.path+' '+m.hash;
    const cli=new CliDecisionAdapter({id:m.id,revision:m.hash,executable:'ssh',args:['-p','22022','-o','BatchMode=yes','-o','ConnectTimeout=8','cc@localhost',remote],limits:{requestBytes:8192,responseBytes:65536,timeoutMs:50000}});
    let calls=0;
    const actual:TypedDecisionResult[]=[];
    const projected:TypedDecisionProjection[]=[];
    const facts:unknown[]=[];
    const adapter:TypedDecisionAdapter={id:cli.id,revision:cli.revision,limits:cli.limits,
      async infer(p:TypedDecisionProjection,signal:AbortSignal){calls++;projected.push(structuredClone(p));facts.push(env.database.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? AND isbn=?',['shop-a',demoRevision,demoIsbn],2));const value=await cli.infer(p,signal);actual.push(value);return value;}};
    const typedDecision=new TypedDecisionElement(adapter);
    for(const mode of ['native','missing','semantic'] as const){
      const before=calls;
      let flow:ExecutionFlowSnapshot|undefined;
      let observation:CatalogDecisionObservation|undefined;
      const outcome=await runCatalogReasoning(env.catalog,{isbn:demoIsbn,revision:demoRevision,budgetCents:4000,...(mode==='missing'?{}:{quantity:2})},{
        typedDecision,previewIntent:mode==='native'?'preview':'Could you tell me what the total would cost?',topology:'fixed',
        current:()=>true,packagePin:sourceHead,observeDecision:v=>{observation=v;},executionFlow:v=>{flow=v;},
        interaction:new InteractionElement({onPrompt:(p,i)=>{assert.equal(i.submit({intentId:p.intentId,revision:p.revision,decisionKey:p.decisionKey,action:'submit',values:{quantity:3}}).accepted,true);}})
      });
      assert.ok(flow);
      const count=calls-before;
      assert.equal(count,mode==='semantic'?1:0);
      if(mode==='native')assert.equal(outcome.status,'COMPLETE');
      if(mode==='missing')assert.equal(outcome.status,'ASK');
      if(mode==='semantic'&&actual.length){
        const selected=actual.at(-1);
        assert.equal(outcome.status,selected?.kind==='choice'&&selected.candidateId==='preview'?'COMPLETE':'ASK');
      }
      if(outcome.status==='COMPLETE'){assert.equal(outcome.value.final.totalCents,3600);assert.equal(outcome.value.final.quantity,3);}
      assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
      let evidence:DecisionEvidence|undefined;
      if(mode==='semantic'){
        assert.ok(observation&&projected.at(-1)&&actual.at(-1)&&facts.at(-1));
        evidence={sourceHead,modelId:m.id,modelRevision:m.hash,runId:observation.runId,observation,projection:projected.at(-1)!,returned:actual.at(-1)!,facts:facts.at(-1),flow,
          terminal:{status:outcome.status,...(outcome.status==='COMPLETE'?{}:{reason:outcome.reason.code})}};
        const feedback=decisionFeedback(evidence);
        assert.equal(feedback.label,'UNLABELED');
      }else assert.equal(observation,undefined);
      results.push({...(evidence?{evidence,feedback:decisionFeedback(evidence)}:{}),model:m.id,weightSha256:m.hash,mode,actualCalls:count,choice:mode==='semantic'?actual.at(-1)??null:null,status:outcome.status,
        ...(outcome.status==='COMPLETE'?{totalCents:outcome.value.final.totalCents}:{reason:outcome.reason.code}),
        runId:flow.records[0]?.runId,decision:flow.records.filter(r=>r.kind==='decision'&&['catalog.preview-intent','catalog-preview-intent'].includes(String(r.metadata&&typeof r.metadata==='object'&&'rule' in r.metadata?r.metadata.rule:'')))});
      console.log(JSON.stringify(results.at(-1)));
    }
  }
}finally{await env.close();}
console.log(JSON.stringify({status:'TYPED_MODEL_ACTUAL_WITNESS',results}));
