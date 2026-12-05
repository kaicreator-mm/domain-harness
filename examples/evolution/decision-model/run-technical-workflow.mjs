// Host-provided command: the trusted host owns lease, exact pins, and professional environment.
import assert from 'node:assert/strict';
import {CliElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
const [exe,...args]=process.argv.slice(2);
assert.ok(exe&&args.length);
const cli=new CliElement(120000,65536);
const outcome=await new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0}).run(root=>root.invokeOutcome(async()=>{
 try{
 const stdout=await cli.run(exe,args,{signal:root.signal});
 const result=JSON.parse(stdout);
 assert.equal(result.status,'V6_TECHNICAL_TRAIN_RELOAD_PASS_NOT_QUALIFIED');
 assert.equal(result.quality,'NOT_QUALIFIED');assert.equal(result.adopted,false);
 return {status:"COMPLETE",value:result};
 }catch(e){const code=e instanceof Error&&/^CLI_[A-Z0-9_-]+$/u.test(e.message)?e.message:"TRAIN_RECEIPT_UNPROVEN";return {status:"FAILED",reason:{code,message:code}};}
}));
console.log(JSON.stringify(outcome));
assert.equal(outcome.status,'COMPLETE');
