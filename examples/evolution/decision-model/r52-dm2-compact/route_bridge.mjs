// Technical-only bridge: no reference loader or arbitrary source path.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {project} from './compact.mjs';
import {loadTechnicalRows,balancedContext,nativeProposal,nativeFacts,screenAdvice} from './research_routes.mjs';
const q=JSON.parse(readFileSync(0,'utf8'));
let result;
if(q.op==='prepare'){
 const rows=loadTechnicalRows(readFileSync(new URL('./m113-compact-train.json',import.meta.url)));
 const pre=project(q.task);
 result={input:pre,context:balancedContext(rows,pre),native:nativeProposal(rows,q.task)};
}else if(q.op==='post'){
 const rows=loadTechnicalRows(readFileSync(new URL('./m113-compact-train.json',import.meta.url)));
 result={context:balancedContext(rows,q.input),native:nativeFacts(q.input)};
}else if(q.op==='screen')result=screenAdvice(q.input,q.output);
else assert.fail('UNKNOWN_OPERATION');
console.log(JSON.stringify(result));
