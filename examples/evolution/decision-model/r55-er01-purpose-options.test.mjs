import assert from 'node:assert/strict';
import fs from 'node:fs';
import {buildPurposeOptions,lookupPurposeOptions} from './r55-er01-purpose-options.mjs';
const x=buildPurposeOptions();
assert.equal(x.options.length,28);
assert.equal(new Set(x.options.map(o=>o.model+'|'+o.purpose)).size,28);
assert.equal(Object.keys(x.sourcePins).length,5);
assert.equal(x.historicalEvidence.matchedCalls,6);
const expected={'deepseek-flash':0.24,'deepseek-v4-pro':0.924,'gpt-6.2-sol':1.8,'gpt-6.2-astra':7.2,'claude-sonnet-5-5':1.8,'claude-opus-5-5':3.6,'gemini-4-carbon':3.6};
for(const o of x.options){assert.equal(o.publicTokenRates.illustrativeUsd,expected[o.model]);assert.equal(o.dispatch,false);assert.equal(o.accountAuthority,'UNKNOWN');assert.equal(o.budgetAuthorization,'NONE');assert.equal(o.qualification,'NOT_VALIDATED');assert.equal(o.need,'UNRESOLVED');assert(o.nativeComparator&&o.metrics.length);assert(o.useDisposition.startsWith(o.model==='gemini-4-carbon'?'EXCLUDED':'NO_USE'));if(o.purpose==='TEACHER')assert(o.teacherPolicy);}
for(const p of x.purposeIds){const q=lookupPurposeOptions(p);assert.equal(q.options.length,7);assert.equal(q.dispatch,false);assert.deepEqual(q.sourcePins,x.sourcePins);}
assert.equal(lookupPurposeOptions('unknown').status,'UNKNOWN_PURPOSE');
assert.equal(lookupPurposeOptions('unknown').dispatch,false);
assert.deepEqual(JSON.parse(fs.readFileSync(new URL('./r55-er01-purpose-options.json',import.meta.url))),x);
console.log(JSON.stringify({status:'PUBLIC_PURPOSE_OPTIONS_PASS',models:7,purposes:4,records:28,priceArithmetic:7,sourcePins:5,unknownPurposeRejection:1,snapshotParity:true,newProviderCalls:0,qualification:'NOT_VALIDATED'}));
