import {writeFileSync,readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {scenario} from './generator.mjs';
import {join} from 'node:path';
const sha=b=>createHash('sha256').update(b).digest('hex'),digest=x=>sha(JSON.stringify(x));
const inventory=JSON.parse(readFileSync(join(process.argv[2],'registered-reload-result.json'))).rows;
const scopes=[['tabular-risk','tabular-risk-01'],['set-ranking','set-ranking-02'],['temporal-risk','temporal-risk-01'],['topology-dependency','topology-dependency-01']];
const splits={fit:{split:'train',start:100,count:48},eval:{split:'dev',start:200,count:16},future:{split:'dev',start:300,count:8}};
const data={};
for(const [scope] of scopes){data[scope]={};for(const [k,s] of Object.entries(splits))data[scope][k]=Array.from({length:s.count},(_,i)=>Array.from({length:5},(_,v)=>scenario(scope,s.split,s.start+i,v))).flat();}
const freeze={status:'FROZEN_PUBLIC_SIMULATOR_NONBLIND_RESEARCH',generator:{source:'examples/evolution/decision-model/r5_1-preparation/r5_1-candidate-generator.mjs',ref:'2c183f5c41436f9d66708796cab246e54585647c',blob:'5d555fb0a8a7307705c15292e20dbfd3dd0fc24a',sha256:sha(readFileSync('generator.mjs'))},splits,variantsPerFamily:5,scopePlan:scopes.map(([scope,recipe])=>({scope,recipe,old:inventory.find(r=>r.recipeRow===recipe&&r.artifact.path.endsWith('-24.json')),candidate:inventory.find(r=>r.recipeRow===recipe&&r.artifact.path.endsWith('-48.json')),data:Object.fromEntries(Object.entries(data[scope]).map(([k,rows])=>[k,{rows:rows.length,families:new Set(rows.map(r=>r.visible.family)).size,digest:digest(rows)}]))})),metric:'mean expected regret vs authored simulator legal optimum; count legal optimum, hard violations, model calls; report old/candidate and strong structured train-only DM0. No claim independent or real-world. Compare fixed 24/48 artifacts, no selection over eval. Future not evaluated in this round; separate actual lifecycle only if positive and no hard regression. Positive growth/repair must be scoped and verified, not inferred from raw parity.',control:'fit least squares logit on public fit split with structure-aware tabular interaction, set context, temporal persistence, graph two-hop mean; no eval labels in inference. Native legal mask and ASK cost.'};
writeFileSync('freeze.json',JSON.stringify(freeze,null,2)+'\n',{flag:'wx'});
writeFileSync('data.json',JSON.stringify(data)+'\n',{flag:'wx'});
console.log(JSON.stringify({freeze:sha(readFileSync('freeze.json')),data:sha(readFileSync('data.json')),scopes:freeze.scopePlan.map(x=>[x.scope,x.data])}));
