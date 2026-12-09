import fs from 'node:fs';import assert from 'node:assert/strict';import {requestFor,bindPolarity,aggregate,labels} from './evidence-polarity.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url))),pack=read('visible-evidence-request-fixtures.json'),source=read('b006-transfer-inputs.json');let tests=0,spans=0;
const check=f=>{f();tests++};
for(const f of pack.cases){const v=source.find(x=>x.id===f.id).input,r=requestFor(v,f.proposal,f.claim),a=r.index.spans.map(()=> 'IRRELEVANT');spans+=a.length;const b=bindPolarity(v,f.proposal,f.claim,r,JSON.stringify(a));assert.equal(b.assessment,'INSUFFICIENT');assert.equal(b.dispatchAllowed,false);assert.deepEqual(b.rows.map(x=>x.text).join(''),v.question)}
for(const [xs,y] of [[['SUPPORT'],'SUPPORTED'],[['SUPPORT','OPPOSE'],'CONFLICT'],[['OPPOSE'],'UNRESOLVED'],[['UNCERTAIN'],'UNRESOLVED'],[['SUPPORT','UNCERTAIN'],'UNRESOLVED'],[['IRRELEVANT'],'INSUFFICIENT'],[['SUPPORT','IRRELEVANT'],'SUPPORTED'],[['OPPOSE','UNCERTAIN'],'UNRESOLVED']])check(()=>assert.equal(aggregate(xs),y));
const f=pack.cases[0],v=source.find(x=>x.id===f.id).input,r=requestFor(v,f.proposal,f.claim),a=r.index.spans.map(()=> 'SUPPORT');
for(const x of [[],[...a,'SUPPORT'],a.map(()=> 'UNKNOWN'),{},null])check(()=>assert.throws(()=>bindPolarity(v,f.proposal,f.claim,r,JSON.stringify(x))));
check(()=>assert.throws(()=>bindPolarity(v,f.proposal,f.claim,{...r,grammar:'changed'},JSON.stringify(a))));
check(()=>assert.equal(bindPolarity(v,f.proposal,f.claim,r,JSON.stringify(a)).fitAuthorized,false));
check(()=>assert.equal(bindPolarity(v,f.proposal,f.claim,r,JSON.stringify(a)).semanticStatus,'UNVERIFIED'));
const out={status:'PASS_STRUCTURAL_ONLY',tests,requests:pack.cases.length,spans,fitAuthorized:false};fs.writeFileSync(new URL('evidence-polarity-test-receipt.json',import.meta.url),JSON.stringify(out,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(out));
