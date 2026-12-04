import assert from 'node:assert/strict';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {BoundedExpressionElement} from '@kaicreator/domain-harness';
import type {StandardWorkflowOutcome} from '@kaicreator/domain-harness';
import {CandidateAssets} from './candidate.js';
import type {Asset} from './candidate.js';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
type QuoteContent={readonly formula:string};
const dir=await mkdtemp(join(tmpdir(),'dh-candidate-'));
const env=await openCatalogDemo();
const expr=new BoundedExpressionElement();
const rootContract='catalog-quote/v1';
const assets=new CandidateAssets<QuoteContent>(dir,rootContract);
const make=(revision:string,formula:string):Asset<QuoteContent>=>({id:'quote-total',revision,rootContract,sourceRef:'actual-demo-catalog/'+demoRevision,content:{formula}});
const get=(key:string)=>({op:'get',path:[key]});
const multiply=JSON.stringify({op:'mul',args:[get('price'),get('quantity')]});
const equivalent=JSON.stringify({op:'mul',args:[get('quantity'),get('price')]});
const wrong=JSON.stringify({op:'add',args:[get('price'),get('quantity')]});
let quantity=2,validationCalls=0;
const verify=async(a:Asset<QuoteContent>):Promise<StandardWorkflowOutcome<{validationRef:string}>>=>{
  validationCalls++;
  const demand={isbn:demoIsbn,revision:demoRevision,quantity,budgetCents:5000};
  const actual=await env.catalog.plan(demand,{maxCalls:2,maxSteps:5,maxDepth:1});
  if(actual.status!=='COMPLETE')return actual;
  // Price is a current authoritative demo fixture fact. The separate Catalog guard rereads SQLite.
  const computed=expr.evaluate(a.content.formula,JSON.stringify({price:1200,quantity}));
  if(computed!==actual.value.totalCents||env.catalog.verifyCurrent(demand,actual.value).status!=='COMPLETE')
    return {status:'REJECT',reason:{code:'QUOTE_VALIDATION_FAILED',message:'QUOTE_VALIDATION_FAILED'}};
  return {status:'COMPLETE',value:{validationRef:'quote-validation/'+contentFingerprint({asset:a,demand,actual:actual.value.totalCents,validationCalls})}};
};
try{
  const base=await assets.store(make('1',multiply)),good=await assets.store(make('2',equivalent)),bad=await assets.store(make('3',wrong));
  const initial={activeRef:base,baselineRef:base};
  assert.equal((await assets.adopt(initial,bad,verify,()=>true,()=>true)).status,'REJECT');
  assert.equal((await assets.adopt(initial,good,verify,()=>false,()=>true)).status,'REJECT');
  await assert.rejects(assets.store({...make('4',multiply),rootContract:'foreign'}),/ASSET_CONTRACT/);
  const adopted=await assets.adopt(initial,good,verify,()=>true,()=>true);
  assert.equal(adopted.status,'COMPLETE');if(adopted.status!=='COMPLETE')throw Error('ADOPT');
  assert.equal(adopted.value.activeRef,good);assert.equal(initial.activeRef,base);
  quantity=3;
  const future=await verify(await assets.read(adopted.value.activeRef));
  assert.equal(future.status,'COMPLETE');
  const rolled=await assets.rollback(adopted.value,verify,()=>true,()=>true);
  assert.equal(rolled.status,'COMPLETE');if(rolled.status!=='COMPLETE')throw Error('ROLLBACK');
  assert.equal(rolled.value.activeRef,base);
  assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
  console.log(JSON.stringify({status:'BUSINESS_CANDIDATE_LIFECYCLE_PASS_SCOPED',base,good,bad,validationCalls,changedQuantity:quantity,adopted:adopted.value,rollback:rolled.value,effects:0}));
}finally{await env.close();await rm(dir,{recursive:true,force:true});}
