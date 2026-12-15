import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from './book-catalog.ts';
const revision='isbn13-2026-11-24',a='9780306406157',b='9780131103627',c='9780140328721';
const folder=mkdtempSync(join(tmpdir(),'dh-m00-catalog-dev-'));
const db=new SQLiteDatabaseElement(join(folder,'catalog.sqlite'));
const catalog=new BookCatalogElement(db,'shop-a');
const input={isbn:a,quantity:2,budgetCents:2500,revision};
const limits={maxCalls:2,maxSteps:5,maxDepth:1};
const complete=(v:any)=>{assert.equal(v.status,'COMPLETE',JSON.stringify(v));return v.value;};
const summarize=(v:any)=>v.status==='COMPLETE'?{status:v.status,totalCents:v.value.totalCents,comparable:v.value.comparable,predecessor:v.value.predecessor}:{status:v.status,reason:v.reason.code};
try{
 db.transaction(tx=>{
  tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);
  tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);
  for(const row of [['shop-a',revision,a,'book-a',1200,200,140],['shop-a',revision,b,'book-b',1000,210,145],['shop-a',revision,c,'book-c',1100,500,180],['shop-b',revision,a,'foreign',1,200,140]])tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',row);
  tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',['shop-a',revision,a,b,'supersedes']);
 });
 const original=complete(await catalog.plan(input,limits));
 assert.deepEqual(original.comparable,[b]);assert.deepEqual(original.predecessor,[b]);
 const unchanged=summarize(catalog.verifyCurrent(input,original));assert.equal(unchanged.status,'COMPLETE');
 db.transaction(tx=>tx.run('UPDATE books SET pages=?,width=? WHERE tenant=? AND isbn=?',[201,140,'shop-a',c]));
 const nearestFresh=summarize(await catalog.plan(input,limits));const nearestStale=summarize(catalog.verifyCurrent(input,original));
 assert.deepEqual(nearestFresh.comparable,[c]);assert.deepEqual(nearestStale.comparable,[b]);
 db.transaction(tx=>{tx.run('DELETE FROM editions WHERE tenant=? AND newer=?',['shop-a',a]);tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',['shop-a',revision,a,c,'supersedes']);});
 const relationFresh=summarize(await catalog.plan(input,limits));const relationStale=summarize(catalog.verifyCurrent(input,original));
 assert.deepEqual(relationFresh.predecessor,[c]);assert.deepEqual(relationStale.predecessor,[b]);
 db.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[1100,'shop-a',a]));
 const priceFresh=summarize(await catalog.plan(input,limits));const priceStale=summarize(catalog.verifyCurrent(input,original));assert.equal(priceFresh.totalCents,2200);assert.equal(priceStale.status,'REJECT');
 const bad=await catalog.plan({...input,quantity:0},limits);assert.equal(bad.status,'REJECT');
 const missing=await catalog.plan({isbn:a,revision},limits);assert.equal(missing.status,'ASK');
 console.log(JSON.stringify({scope:'exposed technical development only; actual installed SDK SQLite and Catalog; no candidate',unchanged,nearest:{fresh:nearestFresh,oldVerification:nearestStale},relation:{fresh:relationFresh,oldVerification:relationStale},price:{fresh:priceFresh,oldVerification:priceStale},negative:{invalid:bad.status,missing:missing.status},effects:0}));
}finally{db.close();rmSync(folder,{recursive:true,force:true});}
