import test from 'node:test';
import assert from 'node:assert/strict';
import {CliKnnRegressor,HttpEmbeddingDecisionAdapter,cosineSimilarity} from '../dist/index.js';
test('向量相似度边界与未运行专业环境时的输入拒绝',async()=>{
  assert.ok(Math.abs(cosineSimilarity([1,2],[1,2])-1)<1e-12);
  assert.equal(cosineSimilarity([1,0],[0,1]),0);
  assert.throws(()=>cosineSimilarity([0,0],[1,2]),/EMBEDDING_VECTOR/);
  assert.throws(()=>cosineSimilarity([1],[1,2]),/EMBEDDING_VECTOR/);
  const k=new CliKnnRegressor('not-executed','1.7.2');
  await assert.rejects(k.predict({features:[[1]],targets:[1],query:[[1]],neighbors:0}),/KNN_INPUT/);
});
test('HTTP 嵌入配置与预取消，禁止获取凭据或发起网络调用',async()=>{
  let calls=0;
  const profile={id:'fixture',revision:'1',model:'fixture',endpoint:'https://example.invalid/embeddings',dimensions:2,limits:{requestBytes:4096,responseBytes:4096,timeoutMs:1000},credential:()=>{calls++;throw Error('not called');},projectQuery:()=> 'fixture',minimumSimilarity:0.3,minimumMargin:0.03};
  assert.throws(()=>new HttpEmbeddingDecisionAdapter({...profile,endpoint:'http://example.invalid'}),/EMBEDDING_PROFILE/);
  const a=new HttpEmbeddingDecisionAdapter(profile);
  await assert.rejects(a.infer({decisionId:'fixture',goal:'fixture',context:null,candidates:[{id:'a',definition:'a'}]},globalThis.AbortSignal.abort()),/EMBEDDING_CANCELLED/);
  assert.equal(calls,0);
});
