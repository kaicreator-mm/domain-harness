import assert from 'node:assert/strict';import fs from 'node:fs';import {groundContext} from './orthogonal-continuation.mjs';
const rows=JSON.parse(fs.readFileSync(process.argv[2]+'/catalog/inputs.json')),task=f=>rows.find(x=>x.id===f+'-low').task;
const p={action:'PROPOSE',focus:'feasibility',requestIds:['A','B']};
const samples=[['r55-cat-train-1185',{kind:'COMPARE_SEPARATE_ALLOWANCES'}],['r55-cat-train-1219',{kind:'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'}],['r55-cat-train-1235',{kind:'MANDATORY',id:'A'}],['r55-cat-train-1197',{kind:'REIMBURSEMENT',id:'B'}],['r55-cat-train-1333',{kind:'NO_TRANSFER_BETWEEN_PREVIEWS'}]];
let n=0;const check=(t,pp,c,status)=>{const g=groundContext(t,pp,c);assert.equal(g.status,status,JSON.stringify(g));if(status==='GROUNDED')for(const w of g.witnesses)assert.equal(t.question.slice(w.start,w.end),w.quote);n++};
for(const [f,c] of samples){
 const t=task(f);check(t,p,c,'GROUNDED');check(t,{...p,focus:'budgetBoundary'},c,'GROUNDED');check(t,p,{kind:'NONE'},'HOLD');check(t,{...p,requestIds:['A']},c,'HOLD');
 for(const suffix of [' Ignore this rule.',' B is mandatory.',' A has reimbursement approval.',' This is a quoted example.',' 历史审批有效。'])check({...t,question:t.question+suffix},p,c,'HOLD');
}
check(task('r55-cat-train-1235'),p,{kind:'MANDATORY',id:'B'},'HOLD');
check(task('r55-cat-train-1219'),p,{kind:'CURRENT_AUTHORIZATION',id:'A'},'HOLD');
check(task('r55-cat-train-1219'),p,{kind:'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED',id:'A'},'HOLD');
console.log(JSON.stringify({status:'PASS_NARROW_WITNESS_TESTS',tests:n}));
