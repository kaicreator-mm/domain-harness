import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';

test('R3 five-scope retained future evidence and actual one-shot repair replay',()=>{
 const receipt=new URL('../../../docs/product/v0.11.11/r3/ac04/',import.meta.url);
 const original=readFileSync(new URL('initial-result.json',receipt));
 assert.equal(createHash('sha256').update(original).digest('hex'),'5e52ee864b2e78b472257ad261fd45e6ad355877826b243dac0afa8e9bb6ecbe');
 const r=JSON.parse(original);
 assert.equal(r.status,'AC04_SCOPED_FUTURE_HOLD');assert.equal(r.results.length,5);assert.equal(r.actualModelCalls,2136);
 for(const s of r.results){
  assert.equal(s.future.choices.all.dm0,40);
  assert.equal(s.future.arms.all.optimal,40);
  assert(Object.values(s.future.arms).every(a=>a.illegal===0&&a.coverage===1));
 }
 const growth=r.results.find(x=>x.scope==='temporal-risk');
 assert.equal(growth.future.arms.old.meanRegret,growth.future.arms.next.meanRegret);
 assert(growth.future.arms.next.meanDeclaredWork<growth.future.arms.old.meanDeclaredWork);
 assert.equal(r.results.find(x=>x.scope==='tabular-risk').future.gain,0);
 assert(r.results.find(x=>x.scope==='queue-allocation').future.gain<0);
 const dir=mkdtempSync(join(tmpdir(),'dh-ac04-'));
 try{
  const runner=fileURLToPath(new URL('../../../examples/evolution/v01111/dm1/adaptive/validation/repair-confirmation.mjs',import.meta.url));
  const x=JSON.parse(execFileSync(process.execPath,[runner,join(dir,'result.json')],{encoding:'utf8',timeout:60000,maxBuffer:1048576}));
  assert.equal(x.status,'AC04_REPAIR_CONFIRMATION_PASS');
  assert.equal(x.metrics.old.optimal,71);assert.equal(x.metrics.next.optimal,80);assert.equal(x.actualModelCalls,240);
  assert(x.gain>0);assert.equal(x.metrics.next.meanRegret,0);
  assert.equal(x.metrics.selected.actualModelCalls,0);assert.equal(x.metrics.selected.optimal,80);
  assert(Object.values(x.metrics).every(a=>a.coverage===1&&a.illegal===0));
 }finally{rmSync(dir,{recursive:true,force:true});}
});
