import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {bind,digest} from '../r52-dm2-compact/compact.mjs';
import {nativeFacts,nativeProposal,loadTechnicalRows} from '../r52-dm2-compact/research_routes.mjs';
const x=JSON.parse(readFileSync(0,'utf8')),t=x.task;
const menu=[
 ['clarifyCriterion',[],'Ask which decision criterion to use'],
 ['remaining',['A'],'Only first preview: remaining allowance'],
 ['remaining',['B'],'Only second preview: remaining allowance'],
 ['increment',['A','B'],'Compare incremental spend'],
 ['largerRemaining',['A','B'],'Compare remaining allowance, prefer eligible with larger reserve'],
 ['feasibility',['A','B'],'Check both previews for feasibility under own allowances'],
 ['budgetBoundary',['A'],'First preview: exact budget boundary'],
 ['budgetBoundary',['B'],'Second preview: exact budget boundary'],
 ['feasibility',['A'],'Check only first preview feasibility']
].map(([focus,requestIds,label],i)=>({code:String(i+1),label,proposal:{action:requestIds.length?'PROPOSE':'ASK',focus,requestIds}}));
for(const m of menu)bind(t,m.proposal);
if(x.mode==='menu'){console.log(JSON.stringify(menu));process.exit(0)}
let selected,source;
if(x.mode==='native'){
 const rows=loadTechnicalRows(readFileSync(new URL('../r52-dm2-compact/m113-compact-train.json',import.meta.url)));
 source=nativeProposal(rows,t);selected={proposal:source.proposal};
}else{
 assert(x.mode==='model');selected=menu.find(m=>m.code===x.code);assert(selected,'UNKNOWN_MENU_CODE');
}
const p=selected.proposal;bind(t,p);
const child=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task:t,proposal:p,world:x.world}),encoding:'utf8',timeout:30000});
assert.equal(child.status,0,child.stderr);const host=JSON.parse(child.stdout);assert.equal(host.effects,0);
for(const rec of host.receipts){assert.equal(rec.resultDigest,digest(rec.result));assert(rec.runId&&rec.scopeId)}
const facts=host.status==='OBSERVED'?nativeFacts(host.post):null;
const sourceLinks=host.links??{};
console.log(JSON.stringify({proposal:p,host,facts,sourceLinks,nativeSource:source??null}));
