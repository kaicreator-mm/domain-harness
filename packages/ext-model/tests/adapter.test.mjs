import test from 'node:test';
import assert from 'node:assert/strict';
import {CliDecisionAdapter} from '../dist/index.js';
const projection={decisionId:'preview',goal:'read only',context:{text:'quote'},candidates:[{id:'preview',definition:'read'}]};
const make=(code)=>new CliDecisionAdapter({executable:process.execPath,args:['-e',code],id:'transport-fixture',revision:'1',limits:{requestBytes:4096,responseBytes:1024,timeoutMs:1000}});
test('实际 CLI 输入及结果合同；测试进程不是实际模型',async()=>{
  const a=make("let s='';process.stdin.on('data',c=>s+=c);process.stdin.on('end',()=>{const v=JSON.parse(s);console.log(JSON.stringify({kind:'choice',candidateId:v.candidates[0].id}))})");
  assert.deepEqual(await a.infer(projection,new globalThis.AbortController().signal),{kind:'choice',candidateId:'preview'});
  await assert.rejects(make("console.log(JSON.stringify({kind:'choice',candidateId:'foreign'}))").infer(projection,new globalThis.AbortController().signal),/NATIVE_DECISION_RESPONSE/);
  await assert.rejects(a.infer(projection,globalThis.AbortSignal.abort()),/CLI_CANCELLED/);
});
