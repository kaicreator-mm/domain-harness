// Host-provided command: the trusted host owns lease, exact pins, and professional environment.
import assert from 'node:assert/strict';
import {CliElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
const [exe,...args]=process.argv.slice(2);
assert.ok(exe&&args.length);
const cli=new CliElement(120000,65536);
const outcome=await new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0}).run(root=>root.invoke(async()=>{
 const stdout=await cli.run(exe,args,{signal:root.signal});
 const result=JSON.parse(stdout);
 assert.equal(result.status,'V6_TECHNICAL_TRAIN_RELOAD_PASS_NOT_QUALIFIED');
 assert.equal(result.quality,'NOT_QUALIFIED');assert.equal(result.adopted,false);
 return result;
}));
console.log(JSON.stringify(outcome));
assert.equal(outcome.status,'COMPLETE');
