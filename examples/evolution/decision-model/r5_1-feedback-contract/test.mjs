import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';import {createTechnicalCollector} from './collector.mjs';
const c=JSON.parse(readFileSync(new URL('./precontract.json',import.meta.url)));
const reg=JSON.parse(readFileSync('scope-registration.json')).scopes.find(s=>s.scopeId===c.originalScopeId),recipeRow=reg.experimentDetails.find(r=>r.experimentRowId===c.prior.name);
const modelPath='model.json',dataVersion='technical-fixture-v1';let native=0,seen=new Set();
const args={mode:'UNSEALED_TECHNICAL_FIXTURE',registration:reg,recipeRow,modelPath,dataVersion,executeNative:async(s,a,id)=>{native++;assert(!Object.hasOwn(s,'hidden'));assert(!seen.has(id));seen.add(id);return {action:a,loss:a==='MONITOR'?(Number(id.split('-').at(-1))%3===0?8:0):a==='INSPECT'?2:3,effects:0}}};
const collect=createTechnicalCollector(args),events=[];
for(let i=0;i<60;i++){const z=(i%10)/10;events.push(await collect({episodeId:'e-'+i,family:'f-'+Math.floor(i/5),visible:{temperature:z,vibration:z,load:z,age:z,unsafe:i%10===9,inspectAvailable:i%4!==0,hidden:'not passed'}}))}
assert.equal(native,60);assert.equal(new Set(events.map(x=>x.runId)).size,60);assert(events.every(x=>!Object.hasOwn(x.visible,'hidden')&&(x.action==='MONITOR'?x.observed&&[0,1].includes(x.label):!x.observed&&x.label===null)));
let rejects=0;for(const f of [()=>createTechnicalCollector({...args,mode:'FORMAL_SOURCE'}),()=>createTechnicalCollector({...args,recipeRow:{...recipeRow,recipeDigest:'bad'}})]){assert.throws(f);rejects++}
await assert.rejects(()=>collect({episodeId:'e-0',family:'f-0',visible:events[0].visible}));rejects++;
const bad=createTechnicalCollector({...args,executeNative:async(s,a)=>({action:a,loss:7,effects:0})});await assert.rejects(()=>bad({episodeId:'bad',family:'bad',visible:events[0].visible}));rejects++;
const extra=createTechnicalCollector({...args,executeNative:async(s,a)=>({action:a,loss:a==='MONITOR'?0:a==='INSPECT'?2:3,effects:0,hidden:1})});await assert.rejects(()=>extra({episodeId:'extra',family:'bad',visible:events[0].visible}));rejects++;
const observed=events.filter(x=>x.observed);assert(observed.length>0&&observed.length<60&&new Set(observed.map(x=>x.label)).size===2);
console.log(JSON.stringify({status:'ACTUAL_TECHNICAL_COLLECTOR_PASS',nativeCalls:native,events:events.length,observed:observed.length,excluded:events.length-observed.length,observedFamilies:new Set(observed.map(x=>x.family)).size,labels:[observed.filter(x=>x.label===0).length,observed.filter(x=>x.label===1).length],rejects,formalSource:'NOT_ADMITTED',training:'NOT_RUN'}));
