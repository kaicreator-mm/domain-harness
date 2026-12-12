import assert from 'node:assert/strict';import {contextMenu} from './orthogonal-context-menu.mjs';
let n=0;
for(const ids of [['A'],['B'],['A','B']])for(const focus of ['remaining','increment','largerRemaining','feasibility','budgetBoundary']){
 const v={requestIds:ids},p={action:'PROPOSE',focus,requestIds:ids},o=contextMenu(v,p,'ORTHOGONAL'),l=contextMenu(v,p,'FOCUS_CONDITIONED');
 assert.deepEqual(o,contextMenu(v,{...p,focus:'budgetBoundary'},'ORTHOGONAL'));
 assert(l.every(x=>o.some(y=>JSON.stringify(x)===JSON.stringify(y))));assert(o.some(x=>x.kind==='CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'&&!Object.hasOwn(x,'id')));assert(o.every(x=>!x.id||ids.includes(x.id)));n++;
}
assert.deepEqual(contextMenu({requestIds:['A','B']},{action:'ASK',focus:'clarifyCriterion',requestIds:[]},'ORTHOGONAL'),[]);n++;
assert.throws(()=>contextMenu({requestIds:['A']},{action:'PROPOSE',focus:'remaining',requestIds:['B']},'ORTHOGONAL'));n++;
assert.throws(()=>contextMenu({requestIds:['A','A']},{action:'PROPOSE',focus:'remaining',requestIds:['A']},'ORTHOGONAL'));n++;
console.log(JSON.stringify({status:'PASS_TECHNICAL_MENU_ONLY',tests:n}));
