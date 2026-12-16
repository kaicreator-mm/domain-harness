import test from 'node:test';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';

test('R3 actual portable DM1 composition, selection and fail-closed fallback',()=>{
 const runner=fileURLToPath(new URL('../../../examples/evolution/v01111/dm1/adaptive/composition/verify.mjs',import.meta.url));
 const result=JSON.parse(execFileSync(process.execPath,[runner],{encoding:'utf8',timeout:60000,maxBuffer:1048576}));
 assert.equal(result.status,'AC01_ACTUAL_ADAPTIVE_COMPOSITION_PASS');
 assert.equal(result.scopes.length,2);
 for(const s of result.scopes){assert.equal(s.development.composition.modelCalls,40);assert.equal(s.development.selected.modelCalls,0);assert.equal(s.development.selected.optimal,20);assert.equal(s.secondFallback.trace.modelCalls,1);}
 assert.equal(result.cartAbstain.trace.fallbackReason,'abstain');
 assert.equal(result.cartAbstain.action,'read-b');
});
