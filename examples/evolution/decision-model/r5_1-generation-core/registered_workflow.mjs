// Unified research-only consumption of the exact previously registered model assets.
// Specialized adapters retain projection, native legality, inference and execution.
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {resolve,relative} from 'node:path';
const rootDefault=fileURLToPath(new URL('../',import.meta.url));
const need=(v,m)=>{if(!v)throw Error(m)};
const sha=b=>createHash('sha256').update(b).digest('hex');
const git=b=>createHash('sha1').update(Buffer.concat([Buffer.from('blob '+b.length+'\0'),b])).digest('hex');
const pin=(p,b,h)=>{const v=readFileSync(p);need(git(v)===b&&(!h||sha(v)===h),'pinned bytes: '+p);return v};
const read=(p,b,h)=>JSON.parse(pin(p,b,h));
const prefix='examples/evolution/decision-model/';
const local=(root,p)=>{need(p.startsWith(prefix),'registered path');const path=resolve(root,p.slice(prefix.length));need(!relative(root,path).startsWith('..'),'registered path boundary');return path};
const adapters={
 tabular:['tabular_workflow.mjs','runTabular'],
 extended:['extended-tabular/extended_workflow.mjs','runTabular'],
 set:['set-ranking/set_workflow.mjs','runSet'],
 temporal:['temporal-risk/temporal_workflow.mjs','runTemporal'],
 graph:['topology-dependency/graph_workflow.mjs','runGraph']
};
export async function runRegistered({root=rootDefault,registrationPath,request,visible,executeNative}){
 need(request&&request.mode==='RESEARCH_ONLY'&&typeof executeNative==='function','research only');
 need(Object.keys(request).sort().join('|')===['candidateDigest','families','mode','recipe','scopeId'].sort().join('|'),'request fields');
 const reg=read(registrationPath,'81663a8986e597ec36aa9d762a9cd673d73b68f5');
 const registry=read(new URL('./registered-batches.json',import.meta.url),'26a96c2c2149822df69e5551be89c8b7bfd8a3d0');
 const catalog=read(resolve(root,'r5_1-boundary-catalog/catalog.json'),'59a896284f34d19de35bfcefe9c00162f4095731');
 const hits=registry.batches.flatMap(b=>b.rows.filter(x=>b.scope===request.scopeId&&x.recipe===request.recipe&&x.families===request.families).map(row=>({b,row})));
 need(hits.length===1,'registered route');const {b,row}=hits[0];
 const m=catalog.models.find(x=>x.scopeId===request.scopeId&&x.recipe===request.recipe&&x.families===request.families);
 need(m&&m.training.asset.sha256===request.candidateDigest&&row.asset.sha256===request.candidateDigest&&m.dev.candidateDigest===request.candidateDigest,'candidate identity');
 need(m.recipeDigest===row.recipeDigest&&m.coverageRowDigest===row.coverageRowDigest&&m.training.consumedDigest===row.consumedDigest,'catalog identity');
 need(m.selectedOffset===m.dev.askOffset&&Object.values(m.research).every(x=>x.selectedOffset===m.selectedOffset),'historical offset');
 const registration=reg.scopes.find(s=>s.scopeId===b.scope),recipeRow=registration.experimentDetails.find(r=>r.experimentRowId===row.recipe);
 need(recipeRow.recipeDigest===row.recipeDigest&&recipeRow.coverageRowDigest===row.coverageRowDigest,'recipe registration');
 const modelPath=local(root,row.asset.path);pin(modelPath,row.asset.blob,row.asset.sha256);
 const tr=read(local(root,b.receipt.path),b.receipt.blob,b.receipt.sha256);
 const asset=tr.assets.find(x=>x.experimentRowId===row.recipe&&x.families===row.families);
 need(asset&&asset.candidateDigest===request.candidateDigest&&asset.actualConsumedRowsDigest===row.consumedDigest&&asset.referenceSealDigest===row.referenceSealDigest,'training receipt identity');
 const [adapter,fn]=adapters[b.id];const adapterPath=resolve(root,'r5_1-training',adapter);
 for(const p of m.runtime)pin(local(root,p.path),p.blob,p.sha256);
 need(m.runtime.some(p=>local(root,p.path)===adapterPath),'workflow pin');
 const impl=await import(pathToFileURL(adapterPath).href);
 const result=await impl[fn]({request:{mode:'RESEARCH_ONLY',scopeId:b.scope,contractDigest:registration.contractDigest,registrationDigest:registration.registrationDigest,experimentRowId:row.recipe,recipeDigest:row.recipeDigest,candidateDigest:row.asset.sha256},registration,recipeRow,modelPath,visible,executeNative,askOffset:m.selectedOffset});
 need(result.qualification==='NOT_QUALIFIED'&&result.effects===0,'research result');
 return {batch:b.id,scopeId:b.scope,recipe:row.recipe,families:row.families,candidateDigest:row.asset.sha256,askOffset:m.selectedOffset,result,adoption:'NOT_AUTHORIZED'};
}
