// M163 shared real host. Proposal must be supplied, never silently repaired.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {bind} from '../r52-dm2-compact/compact.mjs';
import {projectObservedPreview,screenResidual} from './m160-preview-boundary.mjs';
const {task,proposal,world,draft,receipts}=JSON.parse(readFileSync(0,'utf8'));
const intent={focus:'feasibility',requestIds:task.requests.map(x=>x.id)};
function validate(){const c=bind(task,proposal);assert(proposal.action==='PROPOSE'&&proposal.focus===intent.focus&&c.length===intent.requestIds.length&&intent.requestIds.every(id=>proposal.requestIds.includes(id)),'EXACT_REQUIRED_SCOPE');return c;}
let c;try{c=validate()}catch(e){console.log(JSON.stringify({status:'REJECT_PROPOSAL',reason:e.message,calls:0,effects:0,receipts:[]}));process.exit(0)}
if(draft!==undefined){const p=projectObservedPreview(task,intent,receipts);try{console.log(JSON.stringify(screenResidual(p,draft)))}catch(e){console.log(JSON.stringify({status:'SCREEN_FAIL',reason:e.message,publishable:false}))}process.exit(0)}
const z=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task,proposal:{...proposal,requestIds:intent.requestIds},world}),encoding:'utf8',timeout:15000});
assert.equal(z.status,0,z.stderr);const h=JSON.parse(z.stdout);assert.equal(h.status,'OBSERVED');assert.equal(h.calls,c.length);assert.equal(h.effects,0);
const p=projectObservedPreview(task,intent,h.receipts);
console.log(JSON.stringify({status:'OBSERVED',calls:h.calls,effects:h.effects,receipts:h.receipts,projection:p}));
