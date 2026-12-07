import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtempSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';
import {AirQualityElement} from '../../../native-domain-app/intent/air-quality.ts';
import {WaterHardnessElement} from '../../../native-domain-app/combined/water-hardness.ts';
const budget={maxCalls:2,maxSteps:5,maxDepth:1},rows=[];
const digest=x=>createHash('sha256').update(JSON.stringify(x)).digest('hex');
function record(scope,id,input,actual,expected,counters){
 assert.equal(actual.status,expected.status,id);if(expected.code)assert.equal(actual.reason.code,expected.code,id);
 if(expected.value)for(const [k,v] of Object.entries(expected.value))assert.deepEqual(actual.value[k],v,id+':'+k);
 const data={scope,id,input,actual,expected,counters,effects:0,source:'existing read-only native Workflow; synthetic fixture'};rows.push({...data,receiptSHA256:digest(data)});
}
const criteria={tenant:'shop-a',service:'brake',source:'fixture-catalog',policyRevision:'v1',asOf:10,intents:['quote'],quote:70,inspection:'ready'};
for(const [id,patch,exp,limits,ql] of [
 ['approved',{}, {status:'COMPLETE',value:{ruleId:'a-brake',ceiling:80,quote:70,approved:true}}],
 ['exact-ceiling',{quote:80},{status:'COMPLETE',value:{quote:80,ceiling:80}}],
 ['over-ceiling',{quote:81},{status:'REJECT',code:'REPAIR_QUOTE_OVER_LIMIT'}],
 ['pending',{inspection:'pending'},{status:'WAIT',code:'REPAIR_INSPECTION_PENDING'}],
 ['foreign',{tenant:'shop-b'},{status:'REJECT',code:'REPAIR_SCOPE_OR_INPUT'}],
 ['ambiguous',{service:'paint'},{status:'UNKNOWN',code:'REPAIR_RULE_UNRESOLVED'}],
 ['stale',{policyRevision:'v2'},{status:'UNKNOWN',code:'REPAIR_RULE_UNRESOLVED'}],
 ['expired',{asOf:31},{status:'UNKNOWN',code:'REPAIR_RULE_UNRESOLVED'}],
 ['missing',{quote:undefined},{status:'ASK',code:'REPAIR_INPUT_REQUIRED'}],
 ['budget',{}, {status:'FAILED',code:'WORKFLOW_CALL_BUDGET'},{...budget,maxCalls:1}],
 ['partial',{}, {status:'UNKNOWN',code:'REPAIR_QUERY_INCOMPLETE'},budget,{maxVisited:1,maxReturned:5}]
]){
 const x=new RepairQuoteElement('shop-a'),input={...criteria,...patch},r=await x.run(input,limits??budget,ql);
 record('repair-quote','repair-'+id,{request:input,limits:limits??budget,queryLimits:ql??null},r.outcome,exp,{...x.counters,usedRule:r.usedRule??null});
}
const air=index=>({station:'station-a',scheme:'US_EPA_AQI',requestedDay:10,observation:{index,day:10,source:'example-observation'}});
for(const [id,input,exp,limits,ql] of [
 ...[[50,'GOOD'],[51,'MODERATE'],[100,'MODERATE'],[101,'SENSITIVE'],[151,'UNHEALTHY'],[201,'VERY_UNHEALTHY'],[301,'HAZARDOUS'],[500,'HAZARDOUS']].map(([n,c])=>['boundary-'+n,air(n),{status:'COMPLETE',value:{index:n,category:c}}]),
 ['unknown',air(501),{status:'UNKNOWN',code:'AQI_FACT_UNRESOLVED'}],
 ['stale',{...air(50),requestedDay:11},{status:'UNKNOWN',code:'AQI_FACT_UNRESOLVED'}],
 ['pending',{...air(51),pending:true},{status:'WAIT',code:'AQI_OBSERVATION_PENDING'}],
 ['missing',{station:'station-a'},{status:'ASK',code:'AQI_INPUT_REQUIRED'}],
 ['foreign',{...air(51),station:'station-b'},{status:'REJECT',code:'AQI_SCOPE'}],
 ['partial',air(51),{status:'UNKNOWN',code:'AQI_QUERY_INCOMPLETE'},budget,{maxVisited:1,maxReturned:7}]
]){
 const x=new AirQualityElement('station-a');record('air-quality','air-'+id,{request:input,limits:limits??budget,queryLimits:ql??null},await x.run(input,limits??budget,ql),exp,x.counters);
}
const dir=mkdtempSync(join(tmpdir(),'dh-m180-water-'));let db;
try{
 db=new SQLiteDatabaseElement(join(dir,'water.sqlite'));const rev='usgs-hardness-2026-11-24',unit='mg/L as CaCO3';
 db.transaction(tx=>{
 tx.run('CREATE TABLE samples (network TEXT, revision TEXT, id TEXT, hardness INTEGER, temperature INTEGER, day INTEGER, unit TEXT)',[]);
 tx.run('CREATE TABLE water_links (network TEXT, revision TEXT, upstream TEXT, downstream TEXT, relation TEXT)',[]);
 for(const row of [['network-a',rev,'a',120,20,1,unit],['network-a',rev,'b',121,20,1,unit],['network-a',rev,'c',180,20,1,unit],['network-b',rev,'a',181,20,1,unit],['network-b',rev,'foreign',120,20,1,unit],['network-a',rev,'fractional',60.5,20,1,unit]])tx.run('INSERT INTO samples VALUES (?,?,?,?,?,?,?)',row);
 for(const row of [['network-a',rev,'a','b','flows-to'],['network-a',rev,'b','c','flows-to'],['network-a',rev,'c','a','flows-to'],['network-b',rev,'a','foreign','flows-to']])tx.run('INSERT INTO water_links VALUES (?,?,?,?,?)',row);
 });
 const obs={sample:'a',day:1,revision:rev};
 for(const [id,network,input,exp,limits,ql] of [
 ['a','network-a',obs,{status:'COMPLETE',value:{category:'moderately hard',similar:['b'],downstream:['b','c']}}],
 ['b','network-a',{...obs,sample:'b'},{status:'COMPLETE',value:{category:'hard',similar:['a']}}],
 ['foreign','network-b',obs,{status:'COMPLETE',value:{category:'very hard',similar:['foreign'],downstream:['foreign']}}],
 ['fractional','network-a',{...obs,sample:'fractional'},{status:'UNKNOWN',code:'WATER_RULE_UNRESOLVED'}],
 ['stale','network-a',{...obs,day:2},{status:'UNKNOWN',code:'WATER_SAMPLE_UNRESOLVED'}],
 ['missing','network-a',{}, {status:'ASK',code:'WATER_INPUT_REQUIRED'}],
 ['budget','network-a',obs,{status:'FAILED',code:'WORKFLOW_CALL_BUDGET'},{...budget,maxCalls:1}],
 ['partial','network-a',obs,{status:'UNKNOWN',code:'WATER_RULE_UNRESOLVED'},budget,{maxVisited:1,maxReturned:2}]
 ]){
 const x=new WaterHardnessElement(db,network);record('water-hardness','water-'+id,{network,request:input,limits:limits??budget,queryLimits:ql??null},await x.classify(input,limits??budget,ql),exp,{handling:x.handled});
 }
}finally{db?.close();rmSync(dir,{recursive:true,force:true});}
const out=process.argv[2];assert(out);writeFileSync(out,JSON.stringify({schema:'dh-m180-native-workflow-audit/v1',sdk:'pinned installed public SDK',rows,modelCalls:0,effects:0,summary:Object.fromEntries([...new Set(rows.map(x=>x.scope))].map(s=>[s,rows.filter(x=>x.scope===s).length]))},null,2)+'\n');
console.log(JSON.stringify({rows:rows.length,scopeCounts:Object.fromEntries([...new Set(rows.map(x=>x.scope))].map(s=>[s,rows.filter(x=>x.scope===s).length])),modelCalls:0,effects:0}));
