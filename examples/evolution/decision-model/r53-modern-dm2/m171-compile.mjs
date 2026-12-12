import assert from 'node:assert/strict';import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';import {spawnSync} from 'node:child_process';import {createHash} from 'node:crypto';import {renderRelation} from './m170-relation.mjs';
const [panel,refsFile,out]=process.argv.slice(2);const rows=JSON.parse(readFileSync(panel)),refs=JSON.parse(readFileSync(refsFile));assert.equal(rows.length,48);assert.equal(refs.length,36);mkdirSync(out,{recursive:true});const cache=new Map(),ids=new Set(),fam=new Map(),compiled=[];
for(const x of rows){assert(!fam.has(x.family)||fam.get(x.family)===x.split,'FAMILY_SPLIT');fam.set(x.family,x.split);const key=x.family+'|'+x.world;
 if(!cache.has(key)){const z=spawnSync(process.execPath,[new URL('./m163-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task:x.task,proposal:{action:'PROPOSE',focus:'feasibility',requestIds:['A','B']},world:x.world}),encoding:'utf8',timeout:30000});assert.equal(z.status,0,z.stderr);const h=JSON.parse(z.stdout);assert.equal(h.status,'OBSERVED');assert.equal(h.calls,2);assert.equal(h.effects,0);for(const v of h.receipts){assert(!ids.has(v.runId));ids.add(v.runId)}cache.set(key,h)}
 const h=cache.get(key);const row={...x,execution:h};const ref=refs.find(y=>y.id===x.id);
 if(x.split!=='dev'){assert(ref&&ref.split===x.split);assert.equal(renderRelation(x,h.receipts,ref.target).status,'SEMANTIC_REVIEW_REQUIRED');row.target=ref.target;}else assert(!ref,'DEV_LEAK');
 compiled.push(row);
}
assert.equal(cache.size,16);assert.equal(ids.size,32);assert.equal(fam.size,8);
for(const split of ['train','cal','dev']){const b=JSON.stringify(compiled.filter(x=>x.split===split),null,2)+'\n';writeFileSync(out+'/'+split+'.json',b);console.log(split,createHash('sha256').update(b).digest('hex'))}
console.log(JSON.stringify({schema:'dh-m171-compiler/v1',rows:48,train:24,cal:12,dev:12,actualNativeCalls:32,uniqueRunIds:32,matchedReceiptGroups:16,effects:0,devTargets:0}));
