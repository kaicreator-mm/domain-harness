import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {mkdtempSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';

test('R3 actual external derived weights, scoped registration, cache and failure isolation',()=>{
 const dir=new URL('../../../examples/evolution/v01111/dm1/adaptive/derivation/',import.meta.url);
 const registry=JSON.parse(readFileSync(new URL('registry.json',dir)));
 const out=mkdtempSync(join(tmpdir(),'dh-ac02-'));
 const sha=b=>createHash('sha256').update(b).digest('hex');
 try{
  const run=()=>JSON.parse(execFileSync(process.execPath,[fileURLToPath(new URL('derive.mjs',dir)),out],{encoding:'utf8',timeout:60000,maxBuffer:1048576}));
  const first=run(),second=run();
  assert.equal(first.status,'AC02_ACTUAL_EXTERNAL_DERIVATION_PASS');assert.equal(first.results.length,2);
  assert.equal(registry.totalAvailableAssets,60);assert.equal(registry.originalUnrecoveredHold,2);assert.equal(registry.activeSelectionChanged,false);
  for(const [i,r] of first.results.entries()){
   const e=registry.entries[i],b=second.results[i];
   assert(!r.resumed&&b.resumed);assert.deepEqual(r.identity,b.identity);
   assert.equal(r.identity.artifactSha256,e.identity.artifactSha256);
   assert.equal(sha(readFileSync(new URL(e.artifact,dir))),r.identity.artifactSha256);
   assert.equal(sha(readFileSync(join(out,r.fitKey,'model.json'))),r.identity.artifactSha256);
   assert.equal(r.admitted,true);assert.equal(r.derived,0);assert.equal(r.optimal[1],40);
   assert(r.gain>0);assert.equal(r.negatives.failedTrainer,'NO_ARTIFACT');assert(r.negatives.incumbentUnchanged);
  }
 }finally{rmSync(out,{recursive:true,force:true});}
});
