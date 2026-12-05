import test from 'node:test';
import assert from 'node:assert/strict';
import {withKnowledge} from './domain-knowledge-projection.mjs';
const knowledge={contracts:{x:{guidance:'Resolve visible intent; ask if unresolved.'}}};
test('replace only task description, preserve user observations and candidate order',()=>{
 const q={state:JSON.stringify({decisionId:'x',goal:'g',context:{utterance:'yes',visiblePriorTurn:{role:'assistant',text:'offer'},task:'old',request:{quantity:3}}}),questions:{choice:{criteria:{b:'b',a:'a',abstain:'ask'}}}};
 const n=withKnowledge(q,knowledge,'x');assert.deepEqual(n.questions,q.questions);assert.deepEqual(JSON.parse(n.state),{decisionId:'x',goal:'g',context:{utterance:'yes',visiblePriorTurn:{role:'assistant',text:'offer'},task:knowledge.contracts.x.guidance,request:{quantity:3}}});assert.equal(JSON.parse(q.state).context.task,'old');
});
test('reject mismatched contract or missing knowledge',()=>{
 const q={state:JSON.stringify({decisionId:'x',context:{utterance:'yes'}}),questions:{}};
 assert.throws(()=>withKnowledge(q,knowledge,'y'));assert.throws(()=>withKnowledge(q,{contracts:{}},'x'));
});
