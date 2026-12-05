import assert from 'node:assert/strict';
import {test} from 'node:test';
import {readFile} from 'node:fs/promises';
import {parseCsv,validateRecord,aggregateGroups,summarizeNumbers} from '@kaicreator/dh-ext-data';
import {LexicalSearchElement,fuseRankings} from '@kaicreator/dh-ext-knowledge';
import {planDependencies,solveResourceSchedule} from '@kaicreator/dh-ext-solver';
import {rankVectors,EmbeddingRankElement,EmbeddingElement} from '@kaicreator/dh-ext-model';
test('CSV inventory validation and actual grouped numeric summary',()=>{
  const csv='sku,warehouse,quantity\nA,north,2\nB,south,5\nC,north,4\nD,south,1';
  const rows=parseCsv(csv,{maxBytes:1024,maxRows:10,maxColumns:3}).slice(1).map(([sku,warehouse,quantity])=>({sku,warehouse,quantity:Number(quantity)}));
  const schema=[{name:'sku',type:'string'},{name:'warehouse',type:'string'},{name:'quantity',type:'integer'}];
  for(const row of rows)assert.equal(validateRecord(row,schema).valid,true);
  assert.deepEqual(validateRecord({sku:'X',warehouse:'north',quantity:'2',extra:true},schema),{valid:false,issues:[{field:'quantity',code:'TYPE'},{field:'extra',code:'UNKNOWN'}]});
  assert.deepEqual(aggregateGroups(rows.map(r=>({group:r.warehouse,value:r.quantity}))),[
    {group:'north',count:2,sum:6,min:2,max:4,mean:3},{group:'south',count:2,sum:6,min:1,max:5,mean:3}]);
  assert.deepEqual(summarizeNumbers(rows.map(r=>r.quantity)),{count:4,sum:12,min:1,max:5,mean:3});
  assert.throws(()=>summarizeNumbers([Infinity]),/AGGREGATE_VALUE/);
});
test('actual lexical BM25 and archived semantic ranking compose for maintenance search',async()=>{
  const archive=JSON.parse(await readFile(new URL('./fixtures/ext-embedding-actual.json',import.meta.url),'utf8'));
  const docs=[{id:'repair',tokens:['设备','维修','时间','安排']},{id:'stock',tokens:['图书','库存']}];
  const search=new LexicalSearchElement(docs,{maxDocuments:2,maxTokens:12});
  const lexical=search.search(['维修','时间'],2);
  assert.deepEqual(lexical.map(x=>x.id),['repair']);assert.deepEqual(lexical[0].matchedTerms,['维修','时间']);
  assert.deepEqual(search.search(['不存在'],2),[]);
  const semantic=rankVectors(archive.vectors[0],docs.map((doc,i)=>({id:doc.id,vector:archive.vectors[i+1]})),2);
  assert.deepEqual(semantic.map(x=>x.id),['repair','stock']);
  const result=fuseRankings([{ids:lexical.map(x=>x.id)},{ids:semantic.map(x=>x.id)}],2);
  assert.equal(result[0].id,'repair');assert.equal(result[0].sourceRanks.length,2);
  assert.throws(()=>new LexicalSearchElement(docs,{maxDocuments:1,maxTokens:12}),/LEXICAL_LIMIT/);
});
test('dependency graph layers, critical path and actual constrained scheduling',()=>{
  const tasks=[{id:'inspect',duration:2,after:[],machine:'bench'},{id:'parts',duration:3,after:[],machine:'bench'},{id:'repair',duration:4,after:['inspect','parts'],machine:'repair'},{id:'test',duration:1,after:['repair'],machine:'bench'}];
  const result=planDependencies(tasks);
  assert.deepEqual(result.layers,[['inspect','parts'],['repair'],['test']]);
  assert.deepEqual(result.criticalPath,['parts','repair','test']);assert.equal(result.makespan,8);
  assert.deepEqual(result.earliest,{inspect:0,parts:0,repair:3,test:7});
  const schedule=solveResourceSchedule({tasks,horizon:12,closed:{}},{maxNodes:100000,timeoutMs:2000});
  assert.equal(schedule.status,'COMPLETE');assert.equal(schedule.value.makespan,10);
  assert.throws(()=>planDependencies([{id:'a',duration:1,after:['b']},{id:'b',duration:1,after:['a']}]),/DEPENDENCY_CYCLE/);
});
test('embedding rank element validates request before external invocation',async()=>{
  const e=new EmbeddingRankElement(new EmbeddingElement({id:'contract',revision:'1',endpoint:'https://example.invalid/embedding',model:'contract',dimensions:2,limits:{requestBytes:4096,responseBytes:4096,timeoutMs:100},credential:()=>{throw Error('UNEXPECTED_CREDENTIAL');}}));
  await assert.rejects(e.rank('query',[{id:'x',text:'a'},{id:'x',text:'b'}],2),/TEXT_RANK_INPUT/);
  const ac=new globalThis.AbortController();ac.abort();await assert.rejects(e.rank('query',[{id:'x',text:'a'}],1,ac.signal),/EMBEDDING_CANCELLED/);
});
