import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';import {pathToFileURL} from 'node:url';import {query,historical} from './query.mjs';
export function lookup(c,s,{scope,recipe,families,stratum,shape}){
 if(scope==='P07'){assert(recipe===undefined&&families===undefined&&stratum===undefined&&shape===undefined,'technical feedback filter');return {status:s.feedback.status,feedback:s.feedback,blockers:s.blockers.filter(b=>b.id==='P07')}}
 if(scope==='generation'){assert(recipe===undefined&&families===undefined&&stratum===undefined&&shape===undefined,'technical generation filter');return {status:s.generation.status,generation:s.generation,blockers:s.blockers.filter(b=>b.id==='D1-11')}}
 if(scope==='P02'||scope==='P06'){assert(families===undefined&&stratum===undefined&&shape===undefined,'historical filter');return {...historical(c,scope,recipe),blockers:s.blockers.filter(b=>b.id==='P02_P06')}}
 const r=query(c,{scope,recipe,families,stratum});
 const models=r.models.map(m=>{const p=s.resources.find(x=>x.scope===m.scope&&x.recipe===m.recipe&&x.families===m.families&&x.candidateDigest===m.training.asset.sha256);assert(p,'resource identity');const shapes=p.shapes.filter(x=>shape===undefined||x.shape===shape);assert(shapes.length,'unmeasured shape');return {...m,resource:{...p,shapes}}});
 return {...r,models,limits:[...r.limits,...s.limits]};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){const c=JSON.parse(readFileSync(new URL('./catalog.json',import.meta.url))),s=JSON.parse(readFileSync(new URL('./supplement.json',import.meta.url)));const [scope,recipe,families,stratum,shape]=process.argv.slice(2);console.log(JSON.stringify(lookup(c,s,{scope,recipe,families:families===undefined?undefined:Number(families),stratum,shape:shape===undefined?undefined:Number(shape)}),null,2))}
