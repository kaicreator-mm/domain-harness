import assert from 'node:assert/strict';
import {compileInventoryIntent as compile} from './intent-sft.mjs';
const h='a'.repeat(64);
const row={domain:'inventory-fulfillment',split:'train',family:'fixture-A',templateGroup:'template-A',translationGroup:'translation-A',language:'en',question:'Can I receive part of this order?',caseId:'A-low',sourceDigest:h,annotationDigest:h,disposition:'ACCEPT_CANDIDATE',rights:'RESEARCH_TRAIN_ALLOWED',lineageStatus:'GROUP_BOUND',label:{ask:false,focus:['partial_quantity']}};
const second={...row,caseId:'A-high',sourceDigest:'b'.repeat(64),hostOnlyStock:999,posteriorFacts:{permissionConsumed:true}};
const zh={...row,family:'fixture-B',templateGroup:'template-B',translationGroup:'translation-B',language:'zh',question:'库存数量是否已核实，能否预留？',caseId:'B',label:{ask:false,focus:['reservation_authority','stock_evidence']}};
const other={split:'dev',family:'dev-X',templateGroup:'template-X',translationGroup:'translation-X'};
const good=compile([row,second,zh],[other]);
assert.equal(good.status,'SFT_PROJECTION_CANDIDATE');
assert.equal(good.sourceCases,3);assert.equal(good.visibleExamples,2);
assert.equal(good.rows[0].cases.length,2);
assert.equal(good.rows[0].messages[1].content,row.question);
assert.equal(good.rows[0].messages[2].content,'{"ask":false,"focus":["partial_quantity"]}');
assert.equal(good.rows[0].lossRole,'assistant');
assert.equal(good.fitAuthorized,false);assert.equal(good.dispatch,false);
assert(!JSON.stringify(good.rows[0].messages).includes('999'));
assert.deepEqual(compile([zh,second,row],[other]),good);
const ask=compile([{...row,label:{ask:true,focus:[]}}],[other]);assert.equal(ask.status,'SFT_PROJECTION_CANDIDATE');
const cases=[
 [[],[other]],[ [row],[] ],
 [[{...row,split:'cal'}],[other]],[[{...row,split:'independent'}],[other]],
 [[{...row,rights:'UNKNOWN'}],[other]],[[{...row,lineageStatus:'UNRESOLVED'}],[other]],[[{...row,disposition:'HOLD'}],[other]],
 [[{...row,label:{ask:false,focus:['stock=999']}}],[other]],[[{...row,label:{ask:true,focus:['availability']}}],[other]],
 [[{...row,label:{ask:false,focus:['availability','availability']}}],[other]],
 [[{...row,label:{ask:false,focus:['availability'],stock:999}}],[other]],
 [[{...row,sourceDigest:'invalid'}],[other]],
 [[row,row],[other]],[[row,{...second,label:{ask:false,focus:['availability']}}],[other]],
 [[row,{...second,question:'Can I receive all of it?'}],[other]],
 [[row,{...second,family:'different'}],[other]],
 [[row],[{...other,family:row.family}]],[[row],[{...other,templateGroup:row.templateGroup}]],[[row],[{...other,translationGroup:row.translationGroup}]],
 [[row],[{...other,split:'test'}]],[[row],[{...other,reference:'hidden'}]],[[row],[{...other,templateGroup:''}]]
];
for(const [rows,excluded] of cases){const r=compile(rows,excluded);assert.equal(r.status,'HOLD');assert.equal(r.rows.length,0);assert.equal(r.fitAuthorized,false);assert.equal(r.dispatch,false);}
console.log(JSON.stringify({status:'INVENTORY_INTENT_SFT_FIXTURES_PASS',positiveControls:2,negativeControls:cases.length,fixtureSourceCases:3,fixtureVisibleExamples:2,actualDomainDataRead:false,modelFit:false}));
