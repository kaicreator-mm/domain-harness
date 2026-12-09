import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {digest} from '../r52-dm2-compact/compact.mjs';import {indexQuestion} from '../r55-catalog/visible-span-index.mjs';
const raw=n=>fs.readFileSync(new URL(n,import.meta.url)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex');
const pack=read('residual01-model-diagnostic-inputs.json'),prev=raw('residual01-model-diagnostic-results/gemma-4-12b/residual01-model-diagnostic-actual.jsonl');
assert.equal(sha(prev),'2e80349fe99ff78d61957783b073475f419fa0f923258f20beb821c1d34fbd9e');
const old=raw('residual01-model-diagnostic-controller.mjs').toString();
const start=old.indexOf('const instruction='),end=old.indexOf('async function tok(');assert(start>=0&&end>start);
// Exact frozen pure request builder; compile without model execution or reference labels.
const requestFor=Function('assert','digest','indexQuestion',old.slice(start,end)+'\nreturn requestFor;')(assert,digest,indexQuestion);
const ev=prev.toString().trim().split('\n').map(JSON.parse),notRun=new Set(ev.filter(e=>e.kind==='NOT_RUN').map(e=>e.id)),attempts=ev.filter(e=>e.kind==='ATTEMPT');
function compile(r){const f=requestFor(r);return {id:r.id,taskDigest:r.taskDigest,n:f.n,m:f.m,request:{messages:f.messages,temperature:0,seed:154,max_tokens:160,stream:false,chat_template_kwargs:{enable_thinking:false},grammar:f.grammar}}}
for(const a of attempts)assert.deepEqual(compile(pack.rows.find(r=>r.id===a.id)).request,a.request);
assert.equal(attempts.length,13);assert.equal(notRun.size,34);assert.equal(ev.filter(e=>e.kind==='RESULT'&&e.status==='STOPPED').length,1);
const rows=pack.rows.map(compile);assert.equal(rows.length,48);
const prior=read('residual01-successor-inputs.json');for(const r of prior.rows)assert.deepEqual(rows.find(x=>x.id===r.id),r);
const out={schema:'dh-r55-residual01-portfolio-input/v1',previousJournalSHA256:sha(prev),requestBuilderSHA256:sha(Buffer.from(old)),oldRequestsExact:47,rows};
fs.writeFileSync(process.argv[2],JSON.stringify(out,null,2)+'\n');console.log(JSON.stringify({rows:rows.length,oldRequestsExact:47,sha:sha(fs.readFileSync(process.argv[2]))}));
