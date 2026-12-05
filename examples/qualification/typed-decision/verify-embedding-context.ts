import assert from 'node:assert/strict';
import {writeFile} from 'node:fs/promises';
import {InteractionElement,TypedDecisionElement} from '@kaicreator/domain-harness';
import type {ExecutionFlowSnapshot,TypedDecisionAdapter,TypedDecisionProjection,TypedDecisionResult} from '@kaicreator/domain-harness';
import {HttpEmbeddingDecisionAdapter} from '@kaicreator/dh-ext-model';
import type {EmbeddingDecisionObservation} from '@kaicreator/dh-ext-model';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {runCatalogReasoning} from '../../native-domain-app/combined/catalog-reasoning.js';
import type {CatalogDecisionObservation} from '../../native-domain-app/combined/catalog-reasoning.js';
import {decisionFeedback,evidenceDigest} from '../source-evidence/decision-feedback.js';
import type {DecisionEvidence} from '../source-evidence/decision-feedback.js';
const sourceHead=process.env.DH_SOURCE_HEAD;
assert.ok(sourceHead&&/^[a-f0-9]{40}$/u.test(sourceHead)&&process.env.DH_GLM_API_KEY);
const manifest={id:'zhipu-embedding-3-cosine',endpoint:'https://open.bigmodel.cn/api/paas/v4/embeddings',model:'embedding-3',dimensions:256,
  limits:{requestBytes:8192,responseBytes:65536,timeoutMs:12000},minimumSimilarity:0.3,minimumMargin:0.03,projection:'catalog-visible-prior-turn-v2',
  versionSemantics:'configured API profile, provider weights not independently pinned'};
const provider:EmbeddingDecisionObservation[]=[];
const cli=new HttpEmbeddingDecisionAdapter({...manifest,revision:evidenceDigest(manifest),credential:()=>process.env.DH_GLM_API_KEY!,
  projectQuery:p=>{const c=p.context;if(!c||typeof c!=='object'||Array.isArray(c)||!('utterance' in c)||typeof c.utterance!=='string')throw Error('QUERY');const prior='visiblePriorTurn' in c?c.visiblePriorTurn:undefined;if(prior!==undefined){if(!prior||typeof prior!=='object'||Array.isArray(prior)||!('role' in prior)||!('text' in prior)||typeof prior.text!=='string')throw Error('CONTEXT');return 'Previous '+prior.role+': '+prior.text+'\nCurrent user: '+c.utterance;}return c.utterance;}},
  value=>provider.push(value));
const env=await openCatalogDemo();
let calls=0;
const projected:TypedDecisionProjection[]=[],returned:TypedDecisionResult[]=[],facts:unknown[]=[];
const adapter:TypedDecisionAdapter={id:cli.id,revision:cli.revision,limits:cli.limits,scoreSemantics:cli.scoreSemantics,async infer(p,signal){
  calls++;projected.push(structuredClone(p));facts.push(env.database.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? AND isbn=?',['shop-a',demoRevision,demoIsbn],2));
  const value=await cli.infer(p,signal);returned.push(value);return value;
}};
const results=[];
try{
  for(const mode of ['quote-context','order-context'] as const){
    const before=calls;
    let flow:ExecutionFlowSnapshot|undefined,observation:CatalogDecisionObservation|undefined;
    const outcome=await runCatalogReasoning(env.catalog,{isbn:demoIsbn,revision:demoRevision,budgetCents:4000,quantity:2},{
      typedDecision:new TypedDecisionElement(adapter),previewIntent:'Yes, please.',previewContext:{role:'assistant',text:mode==='quote-context'?'Would you like to see the current total price for these books?':'Shall I reserve these books and place the order for you?'},topology:'fixed',
      current:()=>true,packagePin:sourceHead,observeDecision:v=>{observation=v;},executionFlow:v=>{flow=v;},
      interaction:new InteractionElement({onPrompt:(p,i)=>{assert.equal(i.submit({intentId:p.intentId,revision:p.revision,decisionKey:p.decisionKey,action:'submit',values:{quantity:3}}).accepted,true);}})
    });
    assert.ok(flow);
    const count=calls-before;assert.equal(count,1);
    if(mode==='quote-context')assert.ok(['COMPLETE','ASK'].includes(outcome.status));
    else assert.equal(outcome.status,'ASK');
    // "other" is a semantic negative witness, not an independent acceptance label.
    // Preserve actual classification; the model never gains effect authority.
    if(outcome.status==='COMPLETE'){assert.equal(outcome.value.final.totalCents,3600);assert.equal(outcome.value.final.quantity,3);}
    assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
    let evidence:DecisionEvidence|undefined,actualProvider:EmbeddingDecisionObservation|undefined;
    if(count){
      assert.ok(observation&&projected.at(-1)&&returned.at(-1)&&facts.at(-1)&&provider.at(-1));
      actualProvider=provider.at(-1)!;
      evidence={sourceHead,modelId:cli.id,modelRevision:cli.revision,runId:observation.runId,observation,projection:projected.at(-1)!,returned:returned.at(-1)!,facts:facts.at(-1),flow,
        terminal:{status:outcome.status,...(outcome.status==='COMPLETE'?{}:{reason:outcome.reason.code})}};
      assert.equal(decisionFeedback(evidence).label,'UNLABELED');
      assert.deepEqual(actualProvider.result,evidence.returned);
    }
    results.push({mode,actualCalls:count,status:outcome.status,...(outcome.status==='COMPLETE'?{totalCents:outcome.value.final.totalCents}:{reason:outcome.reason.code}),
      ...(evidence?{evidence,feedback:decisionFeedback(evidence),provider:actualProvider}:{})});
  }
  assert.notEqual(provider[0]?.input[0],provider[1]?.input[0]);
  const report={status:'EMBEDDING_CONTEXT_ACTUAL_PASS_SCOPED',sourceHead,manifest,modelId:cli.id,modelRevision:cli.revision,results,effects:0};
  if(process.env.DH_CONTEXT_EVIDENCE_OUT)await writeFile(process.env.DH_CONTEXT_EVIDENCE_OUT,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({status:report.status,modelRevision:cli.revision,results:results.map(r=>({mode:r.mode,status:r.status,calls:r.actualCalls,choice:r.feedback?.choice,scores:r.provider?.scores})),effects:0}));
}finally{await env.close();}
