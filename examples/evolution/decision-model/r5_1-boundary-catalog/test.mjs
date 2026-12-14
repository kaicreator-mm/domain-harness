import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {query,historical} from './query.mjs';
const c=JSON.parse(readFileSync(new URL('./catalog.json',import.meta.url)));let n=0,h=0,rejected=0;
for(const m of c.models)for(const stratum of Object.keys(m.research)){const r=query(c,{scope:m.scope,recipe:m.recipe,families:m.families,stratum});assert.equal(r.models.length,1);assert.deepEqual(r.models[0].research,{[stratum]:m.research[stratum]});assert.equal(r.models[0].adoption,'NOT_AUTHORIZED');n++}
for(const m of c.historical){const r=historical(c,m.group,m.route);assert.equal(r.models.length,1);assert.equal(r.models[0].research,'NOT_RUN');assert.deepEqual(r.models[0],m);h++}
for(const f of [()=>query(c,{scope:'all'}),()=>query(c,{scope:'P02'}),()=>query(c,{scope:'tabular-risk',recipe:'set-ranking-01'}),()=>query(c,{scope:'tabular-risk',families:12}),()=>query(c,{scope:'temporal-risk',stratum:'test'}),()=>historical(c,'all'),()=>historical(c,'P02','missing')]){assert.throws(f);rejected++}
assert.equal(n,96);assert.equal(h,12);assert.equal(c.modeCoverage.length,20);assert.equal(c.controls.length,144);assert.equal(c.models.flatMap(m=>Object.values(m.research)).filter(p=>p.positiveResearchUtility).length,1);
console.log(JSON.stringify({status:'PASS',exactResearchQueries:n,historicalQueries:h,invalidQueriesRejected:rejected,modeRows:20,controlPanels:144}));
