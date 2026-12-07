import {readFileSync} from 'node:fs';import {spawnSync} from 'node:child_process';import assert from 'node:assert/strict';import {authorize,executeGuarded,screenGuarded} from './m169-scope.mjs';
const x=JSON.parse(readFileSync(0,'utf8'));
const invoke=p=>{const z=spawnSync(process.execPath,['--experimental-transform-types',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task:x.task,proposal:p,world:x.world}),encoding:'utf8',timeout:30000});assert.equal(z.status,0,z.stderr);return JSON.parse(z.stdout)};
let result;
if(x.op==='menu'){result=authorize(x.task,x.turn)}
else if(x.op==='execute'){result=executeGuarded(x.task,x.turn,x.reply,invoke)}
else if(x.op==='screen'){try{result=screenGuarded(x.task,x.turn,x.reply,x.receipts,x.draft)}catch(e){result={status:'SCREEN_REJECT',reason:e.message,publishable:false}}}
else throw Error('OP');
console.log(JSON.stringify(result));
