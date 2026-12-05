// BR04B reproducible train-only driver; separate from BR04A.
import * as mod from './r5-dm1-models.mjs';
import {trainDiagnostics} from './r5-dm1-br04a-train.mjs';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
function deterministic(kind,rows){
 if(kind==="relation-candidate"){const groups={},tot={n:0,success:0};for(const r of rows){for(const c of r.visible.candidates.filter(c=>c.eligible)){const y=+r.observedOutcome.outcomes[c.id].success,key=c.relation[0]+c.relation[1]+Number(c.relation[2]===r.visible.requestType);const g=groups[key]??={n:0,success:0};g.n++;g.success+=y;tot.n++;tot.success+=y}}return {kind,route:"train-relation-frequency-native-cost",groups,prior:tot.success/tot.n,shrink:8}}
 const counts={};for(const r of rows){const h=r.observedOutcome,v=r.visible;const key=[v.signal,h.mode,h.measurements.READ_A,h.measurements.READ_B].join("");counts[key]=(counts[key]??0)+1}
 return {kind,route:"train-joint-belief-native-dp",counts,pseudocount:1};
}
function deterministicAction(mod,asset,v){
 const mask=mod.legal(asset.kind,v);if(mask.length===1)return mask[0];if(!mask.length)throw Error("terminal");
 function pick(scores){return Object.keys(scores).sort((a,b)=>scores[a]-scores[b]||(a<b?-1:a>b?1:0))[0]}
 if(asset.kind==="relation-candidate"){const score=Object.fromEntries(mask.map(a=>{if(a==="ASK")return [a,2];const c=v.candidates.find(c=>c.id===a),key=c.relation[0]+c.relation[1]+Number(c.relation[2]===v.requestType),g=asset.groups[key]??{n:0,success:0};return [a,6*(1-(g.success+asset.shrink*asset.prior)/(g.n+asset.shrink))]}));return pick(score)}
 // Expected future loss using observed TRAIN joint frequencies, exact native read cost, finite recursion.
 const worlds=[];for(let m=0;m<2;m++)for(let a=0;a<2;a++)for(let b=0;b<2;b++)worlds.push({mode:m,obs:{READ_A:a,READ_B:b},weight:(asset.counts[[v.signal,m,a,b].join("")]??0)+asset.pseudocount});
 function solve(state){const compatible=worlds.filter(w=>Object.entries(state.observations).every(([k,z])=>w.obs[k]===z)),total=compatible.reduce((s,w)=>s+w.weight,0);if(!total)throw Error("empty belief");const scores={};for(const a of mod.legal(asset.kind,state)){if(a==="ASK")scores[a]=3;else if(a.startsWith("CHOOSE_"))scores[a]=8*compatible.reduce((s,w)=>s+w.weight*Number(w.mode!==Number(a.slice(-1))),0)/total;else{let loss=state.costs[a];for(let z=0;z<2;z++){const weight=compatible.filter(w=>w.obs[a]===z).reduce((s,w)=>s+w.weight,0);if(weight)loss+=weight/total*solve({...state,remaining:state.remaining-state.costs[a],observations:{...state.observations,[a]:z}}).value}scores[a]=loss}}const action=pick(scores);return {action,value:scores[action]}}
 return solve(v).action;
}
function trainScope(mod,kind,policy,outcome){
 const start=Date.now(),assets=mod.routes(kind,policy,outcome),stat=deterministic(kind,outcome),fitElapsedMs=Date.now()-start,rows=[];
 for(const a of assets){const raw=JSON.stringify(a),b=JSON.parse(raw);let perm=0,permN=0;for(const r of policy){const p=mod.choose(a,r.visible),q=mod.choose(b,r.visible);if(p.action!==q.action||!Object.values(p.scores).every(Number.isFinite))throw Error("reload mismatch");if(kind==="relation-candidate"){permN++;perm+=+(p.action===mod.choose(b,{...r.visible,candidates:r.visible.candidates.slice().reverse()}).action)}}rows.push({route:a.route,asset:a,artifactJsonBytes:raw.length,trainActions:a.trainActions??null,diagnostics:trainDiagnostics(mod,kind,policy,v=>mod.choose(b,v).action),trainPermutation:{strict:perm,n:permN}})}
 return {kind,policyStates:policy.length,outcomeRows:outcome.length,fitElapsedMs,assets:rows,deterministicComparator:{asset:stat,diagnostics:trainDiagnostics(mod,kind,policy,v=>deterministicAction(mod,stat,v))},limits:"Train-only residual state diagnostics, not trajectory quality or heldout utility. The evidence loss target includes incurred cost, which is action-constant per state; native comparator uses future-cost recursion."};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){const [root,out]=process.argv.slice(2);if(!root||!out)throw Error('sealed root and output required');const pins=[{"path":"reference/relation-candidate/train/model-train.json","sha256":"9e0c205f9db3dd74581c196239bd751854a28584bb7098806eaf90ef01a705f0","rows":149},{"path":"reference/relation-candidate/train/outcome-train.json","sha256":"c3ffbbf63c7d690b9ab34f98e64c3613f381b9666bd477522b78d48fe93c8233","rows":150},{"path":"reference/evidence-choice/train/model-train.json","sha256":"f20c9a10f655dd9b8e3cc4f4b08a097b9ff355a013fd99bc4a536f424f588566","rows":810},{"path":"reference/evidence-choice/train/outcome-train.json","sha256":"7af74af6c82ea347a35946ca88081a29adef52d2da3929061f7696c116a79c90","rows":150}];const data=pins.map(p=>{const raw=readFileSync(join(root,p.path));if(createHash('sha256').update(raw).digest('hex')!==p.sha256)throw Error('pin mismatch');const r=JSON.parse(raw);if(r.length!==p.rows)throw Error('count mismatch');return r});const scopes=["relation-candidate","evidence-choice"].map((k,i)=>trainScope(mod,k,data[2*i],data[2*i+1]));writeFileSync(out,JSON.stringify({status:'TRAIN_ONLY_NOT_EVALUATED',pins,scopes},null,2)+'\n');}
export {deterministic,deterministicAction,trainScope};
