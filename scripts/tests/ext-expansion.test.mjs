import assert from 'node:assert/strict';
import {test} from 'node:test';
import {createServer} from 'node:net';
import {mkdtemp,rm,writeFile,readFile} from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {TcpElement,UdpElement} from '@kaicreator/dh-ext-network';
import {parseCsv,formatCsv,diffRecords} from '@kaicreator/dh-ext-data';
import {normalizeText,chunkText} from '@kaicreator/dh-ext-text';
import {fuseRankings} from '@kaicreator/dh-ext-knowledge';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';
import {SourceEvidenceElement} from '@kaicreator/dh-ext-evidence';
import {EmbeddingElement,cosineSimilarity,HttpEmbeddingDecisionAdapter} from '@kaicreator/dh-ext-model';
import {VectorQueryElement} from '@kaicreator/domain-harness';

test('actual TCP device byte stream, complete received values, close/cancel/budget',async()=>{
  const server=createServer(s=>{s.on('error',()=>{});s.on('data',d=>s.write(d));});
  await new Promise((r,j)=>{server.once('error',j);server.listen(0,'127.0.0.1',r);});
  const client=new TcpElement({maxBytes:16,timeoutMs:1000});
  try{
    await client.connect('127.0.0.1',server.address().port);
    const frame=Buffer.from('sensor:23.5');
    await client.send(frame);
    let actual=Buffer.alloc(0);
    while(actual.length<frame.length){const v=await client.receive();assert.ok(v);actual=Buffer.concat([actual,v]);}
    assert.deepEqual(actual,frame);
    await assert.rejects(client.send(Buffer.alloc(17)),/NETWORK_LIMIT/);
    const abort=new globalThis.AbortController();
    const waiting=client.receive(abort.signal);abort.abort();await assert.rejects(waiting,/NETWORK_CANCELLED/);
  }finally{client.close();await new Promise(r=>server.close(r));}
});
test('actual UDP two endpoints, datagram boundary, bounded queue and cancellation',async()=>{
  const a=new UdpElement({maxBytes:64,timeoutMs:1000},2),b=new UdpElement({maxBytes:64,timeoutMs:1000},2);
  try{
    const pa=await a.bind(),pb=await b.bind();
    await a.send(Buffer.from('temperature=23.5'),'127.0.0.1',pb);
    const v=await b.receive();assert.equal(v.port,pa);assert.equal(Buffer.from(v.data).toString(),'temperature=23.5');
    await b.send(Buffer.from('ack:reading'),'127.0.0.1',pa);
    assert.equal(Buffer.from((await a.receive()).data).toString(),'ack:reading');
    await assert.rejects(a.send(Buffer.alloc(65),'127.0.0.1',pb),/NETWORK_LIMIT/);
    const ac=new globalThis.AbortController();const wait=b.receive(ac.signal);ac.abort();await assert.rejects(wait,/NETWORK_CANCELLED/);
    await a.send(Buffer.from('next'),'127.0.0.1',pb);assert.equal(Buffer.from((await b.receive()).data).toString(),'next');
  }finally{a.close();b.close();}
});
test('CSV inventory and actual changed records, quoting, row limit',()=>{
  const l={maxBytes:4096,maxRows:10,maxColumns:4},before=[['sku','name','qty'],['A','book, "red"','2'],['B','လက်စွဲ\nစာအုပ်','3']];
  assert.deepEqual(parseCsv(formatCsv(before,l),l),before);
  assert.deepEqual(parseCsv('\uFEFFA,B\r\n1,2\r\n',l),[['A','B'],['1','2']]);
  assert.deepEqual(parseCsv('a,',l),[['a','']]);assert.deepEqual(parseCsv('""',l),[['']]);
  assert.throws(()=>parseCsv('"unclosed',l),/CSV_SYNTAX/);
  assert.throws(()=>parseCsv('a\nb',{...l,maxRows:1}),/CSV_LIMIT/);
  const keyed=rows=>rows.slice(1).map(([id,name,qty])=>({id,value:{name,qty}}));
  assert.deepEqual(diffRecords(keyed(before),keyed([before[0],['A','book, "red"','4'],['C','new','1']])),{added:['C'],removed:['B'],changed:['A'],unchanged:[]});
});
test('Unicode text NFC and grapheme-preserving chunk offsets',()=>{
  assert.equal(normalizeText('e\u0301\r\nမြန်မာ'),'é\nမြန်မာ');
  const text='中文👩‍💻မြန်မာစာe\u0301',parts=chunkText(text,3,1);
  assert.ok(parts.length>1);assert.equal(parts[0].start,0);assert.equal(parts.at(-1).end,text.length);
  for(const part of parts)assert.equal(part.text,text.slice(part.start,part.end));
  assert.equal(chunkText('👩‍💻a',1)[0].text,'👩‍💻');
  assert.throws(()=>chunkText(text,1,1),/TEXT_LIMIT/);
});
test('keyword/vector retrieval fusion, stable ranks with provenance',()=>{
  const actual=new VectorQueryElement().search([{id:'workshop',item:{},vector:[1,0]},{id:'repair-guide',item:{},vector:[0.9,0.1]}],[1,0],()=>true,{topK:2,maxVisited:2,dimension:2,metric:'COSINE'});
  assert.equal(actual.complete,true);assert.deepEqual(actual.matches.map(v=>v.id),['workshop','repair-guide']);
  const rows=fuseRankings([{ids:['repair-guide','catalog']},{ids:actual.matches.map(v=>v.id)}],3,10);
  assert.equal(rows[0].id,'repair-guide');assert.deepEqual(rows[0].sourceRanks,[{source:0,rank:1},{source:1,rank:2}]);
  assert.throws(()=>fuseRankings([{ids:['a','a']}],2),/RANK_ID/);
  assert.equal(typeof VectorQueryElement,'function');
});
test('actual SDK ordinary workflow candidate adoption, immutable local assets, denied and rollback',async()=>{
  const dir=await mkdtemp(join(tmpdir(),'dh-asset-exp-'));
  try{
    const store=new CandidateAssetElement(dir,'invoice/v1');
    const asset=(revision,content)=>({id:'tax-rule',revision,rootContract:'invoice/v1',sourceRef:'verified-rate',content});
    const a=await store.store(asset('1',{rate:5})),b=await store.store(asset('2',{rate:7}));
    const init={activeRef:a,baselineRef:a};
    const verify=async v=>v.content.rate===7||v.content.rate===5?{status:'COMPLETE',value:{validationRef:'actual-invoice-check'}}:{status:'REJECT',reason:{code:'INVALID',message:'INVALID'}};
    assert.equal((await store.adopt(init,b,verify,()=>false,()=>true)).status,'REJECT');
    const next=await store.adopt(init,b,verify,()=>true,()=>true);assert.equal(next.status,'COMPLETE');
    assert.equal((await store.read(next.value.activeRef)).content.rate,7);
    const back=await store.rollback(next.value,verify,()=>true,()=>true);assert.equal(back.status,'COMPLETE');assert.equal(back.value.activeRef,a);
    await writeFile(join(dir,'f'.repeat(64)+'.json'),Buffer.alloc(65537));await assert.rejects(store.read('f'.repeat(64)),/ASSET_LIMIT/);
    assert.equal((await store.read(a)).content.rate,5);
  }finally{await rm(dir,{recursive:true,force:true});}
});
test('evidence actual value link vs mere scope ancestry, bounded immutable snapshot',()=>{
  const e=new SourceEvidenceElement('inventory','r1');
  const obs=(stage,input,outcome,fromStage)=>({stage,runId:'r',scopeId:'s',implementation:'inventory-counter',revision:'1',input,outcome,...(fromStage?{fromStage}:{})});
  e.observe(obs('source',{sku:'A'},{status:'COMPLETE',value:{qty:3}}));
  assert.throws(()=>e.observe(obs('plan',{qty:2},{status:'COMPLETE',value:{total:6}},'source')),/EVIDENCE_VALUE_LINK_MISMATCH/);
  e.observe(obs('plan',{qty:3},{status:'COMPLETE',value:{total:6}},'source'));
  e.observe(obs('verify',{total:6},{status:'COMPLETE',value:{total:6}},'plan'));
  const report=e.finish({status:'COMPLETE',value:{total:6}});
  assert.equal(report.validation,'PASSED');assert.equal(report.lineage.length,2);
  report.rows[0].output.qty=9;assert.equal(e.finish({status:'COMPLETE',value:{total:6}}).rows[0].output.qty,3);
});
test('embedding public independent element and adapter remain separate',async()=>{
  const profile={id:'local-contract',revision:'1',endpoint:'https://example.invalid/embedding',model:'contract',dimensions:2,limits:{requestBytes:4096,responseBytes:4096,timeoutMs:100},credential:()=>{throw Error('UNEXPECTED_CREDENTIAL');}};
  const e=new EmbeddingElement(profile);
  await assert.rejects(e.embed([]),/EMBEDDING_INPUT/);
  const ac=new globalThis.AbortController();ac.abort();await assert.rejects(e.embed(['a'],ac.signal),/EMBEDDING_CANCELLED/);
  const adapter=new HttpEmbeddingDecisionAdapter({...profile,projectQuery:()=>'',minimumSimilarity:0.5,minimumMargin:0.1});
  await assert.rejects(adapter.infer({candidates:[{id:'a',definition:'a'}]},new globalThis.AbortController().signal),/EMBEDDING_INPUT/);
  assert.equal(cosineSimilarity([1,0],[0,1]),0);
});

test('actual archived independent embeddings drive SDK vector search and knowledge rank fusion without new model calls',async()=>{
  const bytes=await readFile(new URL('./fixtures/ext-embedding-actual.json',import.meta.url));
  assert.equal(createHash('sha256').update(bytes).digest('hex'),'c69ecab5d208bef512d0841890b91da22770d7c3a21bd933164024c000894898');
  const r=JSON.parse(bytes);assert.equal(r.status,'EXT_EMBEDDING_ACTUAL_PASS_SCOPED');assert.equal(r.modelCalls,1);
  const matches=new VectorQueryElement().search(r.vectors.slice(1).map((vector,i)=>({id:String(i),vector,item:r.request[i+1]})),r.vectors[0],()=>true,{topK:2,maxVisited:2,dimension:r.dimensions,metric:'COSINE'});
  assert.equal(matches.complete,true);assert.equal(matches.matches[0].id,'0');
  const fused=fuseRankings([{ids:['0','1']},{ids:matches.matches.map(v=>v.id)}],2);
  assert.equal(fused[0].id,'0');
  assert.ok(r.scores.every((v,i)=>Math.abs(v-cosineSimilarity(r.vectors[0],r.vectors[i+1]))<1e-12));
});
