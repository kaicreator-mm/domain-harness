import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';import {createHash} from 'node:crypto';
const hash=x=>createHash('sha256').update(x).digest('hex');
export function createControl(m,paths,rt){
 const b=readFileSync(paths.control);assert.equal(hash(b),m.control.sha256);
 const all=JSON.parse(b),asset=all.find(x=>x.name===m.recipe&&x.families===m.families);assert(asset);
 // Full original file is hash-verified; individual asset canonical pin is independently checked by Python before execution.
 const source=readFileSync(paths.source,'utf8');assert.equal(hash(source),m.source.sha256);
 const protocol=m.protocol?JSON.parse(readFileSync(paths.protocol)):null;
 if(m.protocol)assert.equal(hash(readFileSync(paths.protocol)),m.protocol.sha256);
 const extract=(a,b)=>{const i=source.indexOf(a),j=source.indexOf(b,i);assert(i>=0&&j>i);return source.slice(i,j)};
 const avg=x=>x.length?x.reduce((a,b)=>a+b,0)/x.length:0;
 let fn;
 if(m.scope==='tabular-risk'){
  fn=new Function('asset','fields',extract('const ctrlScores=','async function controlRun')+'return x=>ctrlScores(Object.fromEntries(fields.map((k,i)=>[k,x[i]]))).MONITOR/8;')(asset,['temperature','vibration','load','age']);
 }else if(m.scope==='set-ranking'){
  fn=new Function('asset','project',extract('const dense=','const choose=')+'return v=>{const s=project(v);return Object.fromEntries(s.candidates.filter(c=>c.eligible).map(c=>[c.id,score(s,c)]))};')(asset,rt.project);
 }else if(m.scope==='temporal-risk'){
  fn=new Function('asset','protocol','avg','project',extract('function probability(','const choose=')+'return v=>probability(project(v));')(asset,protocol,avg,rt.project);
 }else{
  fn=new Function('asset','protocol','avg','project',extract('function features(','const choose=')+'return v=>{const s=project(v);return Object.fromEntries(s.nodes.filter(n=>n.candidate&&n.eligible).map(n=>[n.id,score(s,n.id)]))};')(asset,protocol,avg,rt.project);
 }
 return {run:fn,bytes:Buffer.byteLength(JSON.stringify(asset)),paramsBytes:Buffer.byteLength(JSON.stringify(asset.params))};
}
