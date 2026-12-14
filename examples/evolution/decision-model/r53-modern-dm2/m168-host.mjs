import {readFileSync} from 'node:fs';import {spawnSync} from 'node:child_process';import assert from 'node:assert/strict';import {menu,select,project,screen} from './m168-proposal.mjs';
const x=JSON.parse(readFileSync(0,'utf8'));
try{
 if(x.op==='menu'){console.log(JSON.stringify({menu:menu(x.task)}));process.exit(0)}
 const sel=select(x.task,x.reply);
 if(x.op==='screen'){const pr=project(x.task,sel.proposal,x.receipts);console.log(JSON.stringify(screen(pr,x.draft)));process.exit(0)}
 assert.equal(x.op,'execute');
 if(!sel.calls.length){console.log(JSON.stringify({status:'ASK',...sel,effects:0,receipts:[]}));process.exit(0)}
 const z=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task:x.task,proposal:sel.proposal,world:x.world}),encoding:'utf8',timeout:30000});assert.equal(z.status,0,z.stderr);const h=JSON.parse(z.stdout);assert.equal(h.status,'OBSERVED');assert.equal(h.calls,sel.calls.length);assert.equal(h.effects,0);
 console.log(JSON.stringify({...h,selection:sel,projection:project(x.task,sel.proposal,h.receipts)}));
}catch(e){console.log(JSON.stringify({status:'REJECT',reason:e.message,calls:0,effects:0,receipts:[]}));}
