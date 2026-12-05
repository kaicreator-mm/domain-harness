// Host-provided command: the trusted host owns lease, exact pins, and professional environment.
import assert from 'node:assert/strict';
import {CliElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
const [planSha,timeoutText,exe,...args]=process.argv.slice(2);
const timeoutMs=Number(timeoutText);
assert.ok(/^[a-f0-9]{64}$/u.test(planSha)&&Number.isSafeInteger(timeoutMs)&&timeoutMs>0&&timeoutMs<=1800000&&exe&&args.length);
const cli=new CliElement(timeoutMs,262144);
const outcome=await new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0}).run(root=>root.invokeOutcome(async()=>{
 try{
 const stdout=await cli.run(exe,args,{signal:root.signal});
 const result=JSON.parse(stdout);
 assert.equal(result.status,'DOMAIN_TRAIN_RELOAD_PASS_NOT_QUALIFIED');
 assert.equal(result.quality,'NOT_QUALIFIED');assert.equal(result.adopted,false);
 assert.equal(result.plan_sha256,planSha);assert.ok(Number.isSafeInteger(result.actual_updates)&&result.actual_updates>0&&result.actual_updates===result.planned_updates&&result.skipped_updates===0&&result.changed_tensors>0&&result.finite===true&&result.reload_finite===true);
 return {status:"COMPLETE",value:result};
 }catch(e){const code=e instanceof Error&&/^CLI_[A-Z0-9_-]+$/u.test(e.message)?e.message:"TRAIN_RECEIPT_UNPROVEN";return {status:"FAILED",reason:{code,message:code}};}
}));
console.log(JSON.stringify(outcome));
assert.equal(outcome.status,'COMPLETE');
