// Read-only evidence lookup; never an adoption selector.
import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
export function query(c,{scope,recipe,families,stratum}){
 if(!['original','shape','mechanism',undefined].includes(stratum)||![24,48,undefined].includes(families))throw Error('invalid filter');
 if(!c.models.some(m=>m.scope===scope))throw Error('unknown independent research scope');
 const rows=c.models.filter(m=>m.scope===scope&&(recipe===undefined||m.recipe===recipe)&&(families===undefined||m.families===families));
 if(!rows.length)throw Error('no exact evidence');
 return {status:'RESEARCH_EVIDENCE_ONLY',scope,models:rows.map(m=>({...m,research:stratum===undefined?m.research:{[stratum]:m.research[stratum]}})),limits:c.limits};
}
export function historical(c,group,route){
 if(!['P02','P06'].includes(group))throw Error('unknown historical scope');
 const rows=c.historical.filter(m=>m.group===group&&(route===undefined||m.route===route));if(!rows.length)throw Error('unknown historical route');
 return {status:'HISTORICAL_REPRODUCTION_ONLY_RESEARCH_NOT_RUN',models:rows,limits:c.limits};
}
if(process.argv[1]&&pathToFileURL(process.argv[1]).href===import.meta.url){
 const c=JSON.parse(readFileSync(new URL('./catalog.json',import.meta.url)));
 const [scope,recipe,families,stratum]=process.argv.slice(2);
 console.log(JSON.stringify(scope==='P02'||scope==='P06'?historical(c,scope,recipe):query(c,{scope,recipe,families:families===undefined?undefined:Number(families),stratum}),null,2));
}
