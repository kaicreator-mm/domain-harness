import test from 'node:test';import assert from 'node:assert/strict';import {applyPolicy,resolveClaim} from './residual01-hybrid-policy.mjs';
const S='SUPPORT',O='OPPOSE',I='IRRELEVANT',U='UNCERTAIN';
test('rule-only and missing model preserve deterministic fallback',()=>{assert.deepEqual(applyPolicy('RULE_ONLY',[S,O],[I,S]),[S,O]);for(const p of ['RULE_PRIORITY_FILL','AGREEMENT_OR_ABSTAIN','RULE_PRIORITY_OPPOSE_FILL','RULE_PRIORITY_DISAGREEMENT_ABSTAIN'])assert.deepEqual(applyPolicy(p,[S,I,O],null),[S,I,O]);});
test('model missing is not fabricated irrelevant',()=>assert.deepEqual(applyPolicy('MODEL_ONLY',[S,I],null),[null,null]));
test('fill only unknown rule positions',()=>assert.deepEqual(applyPolicy('RULE_PRIORITY_FILL',[S,I,O],[O,S,I]),[S,S,O]));
test('opposition fill excludes support and uncertainty',()=>assert.deepEqual(applyPolicy('RULE_PRIORITY_OPPOSE_FILL',[I,I,I,S],[S,O,U,O]),[I,O,I,S]));
test('agreement and conflict policies abstain rather than invent label',()=>{assert.deepEqual(applyPolicy('AGREEMENT_OR_ABSTAIN',[S,I,O],[O,I,O]),[null,I,O]);assert.deepEqual(applyPolicy('RULE_PRIORITY_DISAGREEMENT_ABSTAIN',[S,I,O],[O,S,I]),[null,I,O]);});
test('claim aggregation preserves real conflict and explicit abstention',()=>{assert.equal(resolveClaim([S,O]),'CONFLICT');assert.equal(resolveClaim([S,null]),'ABSTAIN');assert.equal(resolveClaim([O]),'UNRESOLVED');assert.equal(resolveClaim([I]),'INSUFFICIENT');assert.equal(resolveClaim([S]),'SUPPORTED');});
test('invalid vectors fail closed',()=>{assert.throws(()=>applyPolicy('RULE_ONLY',[S],[]));assert.throws(()=>applyPolicy('RULE_ONLY',['invalid'],null));assert.throws(()=>applyPolicy('unknown',[S],null));});
