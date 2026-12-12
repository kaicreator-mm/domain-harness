import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const x=read('./r55-er01-runtime-source-capture.json'), old=read('./r55-er01-runtime-options.json');
assert.equal(x.observedDate,'2026-12-11');assert.equal(x.scope,'DATED_PUBLIC_EXCERPTS_NOT_COMPLETE_PAGE_ARCHIVE');
const ids=new Set(x.sources.map(s=>s.id));
assert.equal(ids.size,10);assert.equal(x.sources.length,ids.size);
for(const s of x.sources){assert(s.url.startsWith('https://'));assert(s.excerpt.length>0);assert.equal(createHash('sha256').update(s.excerpt).digest('hex'),s.excerptSHA256);}
assert.equal(x.routes.length,9);
assert.equal(new Set(x.routes.map(r=>[r.provider,r.model,r.endpoint].join('|'))).size,9);
for(const r of x.routes){assert(r.evidence.length>0&&r.evidence.every(id=>ids.has(id)));assert(r.support.startsWith('PUBLIC_DOCUMENTED'));assert(old.providers.some(p=>p.id===r.provider&&p.modelOptions.includes(r.model)));}
for(const p of old.providers)for(const m of p.modelOptions)assert(x.routes.some(r=>r.provider===p.id&&r.model===m));
assert.equal(x.geminiUnenforcedKeywords.length,8);assert.equal(x.accountAuthority,'UNKNOWN');assert.equal(x.liveCapability,'NOT_TESTED');assert.equal(x.dispatch,false);assert.equal(x.qualification,'NOT_VALIDATED');
console.log(JSON.stringify({status:'DATED_PUBLIC_CAPTURE_STATIC_PASS',excerptPins:ids.size,modelEndpointRecords:x.routes.length,geminiUnenforcedKeywords:x.geminiUnenforcedKeywords.length,liveProviderCalls:0}));
