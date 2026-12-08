import assert from 'node:assert/strict';import fs from 'node:fs';import {route,authorizeFallback} from './hybrid-routing.mjs';import {digest} from '../r52-dm2-compact/compact.mjs';
const rows=JSON.parse(fs.readFileSync(new URL('hybrid-fixtures.json',import.meta.url))),task=structuredClone(rows.find(x=>x.id==='FRESH-R55-E2E-05-low').task),withQ=q=>({...task,question:q});
let tests=0;const check=(q,kind,context)=>{const r=route(withQ(q));assert.equal(r.route,kind,q);if(context!==undefined)assert.deepEqual(r.context,context);tests++};
check('A is mandatory for this workshop. B is optional. Check both eligibility.','D0',{kind:'MANDATORY',id:'A'});
check('B is mandatory for this workshop. A is optional. Check both eligibility.','D0',{kind:'MANDATORY',id:'B'});
check('A is not mandatory. Check both separately.','HOLD');
check('A is mandatory. B is mandatory. Check both separately.','HOLD');
check('One is mandatory, but which one is unknown. Check eligibility.','HOLD');
check('Which one needs sponsor reimbursement?','HOLD');
check('A had prior clearance for a different purchase. Check both budgets separately.','D0',{kind:'CURRENT_AUTHORIZATION',id:'A'});
check('A and B have restricted funds; do not pool their allowances. Check eligibility.','D0',{kind:'NO_TRANSFER_BETWEEN_PREVIEWS'});
check('A and B eligibility for the quote.','D0',{kind:'NONE'});
check('Which keeps more of its own allocation after quotes?','MODEL_ORDINARY_ONLY');
const unknown=withQ('Which keeps more of its own allocation after quotes?'),d=route(unknown),p={action:'PROPOSE',focus:'largerRemaining',requestIds:['A','B']};
assert.deepEqual(authorizeFallback(unknown,d,p).context,{kind:'NONE'});tests++;
assert.equal(authorizeFallback(unknown,d,{action:'ASK',focus:'clarifyCriterion',requestIds:[]}).route,'HOLD');tests++;
assert.throws(()=>authorizeFallback(withQ('A is mandatory. Check both eligibility.'),d,p));tests++;
assert.throws(()=>authorizeFallback(unknown,{...d,reason:'ALTERED'},p));tests++;
assert.throws(()=>authorizeFallback(unknown,d,{...p,requestIds:['C']}));tests++;
assert.throws(()=>authorizeFallback(unknown,d,{...p,context:{kind:'MANDATORY',id:'A'}}));tests++;
for(const f of rows){assert.equal(digest(route(f.task)),digest(route(structuredClone(f.task))));}
console.log(JSON.stringify({tests,deterministicChecks:rows.length,status:'PASS_SCOPED'}))
