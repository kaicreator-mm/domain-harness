import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {join} from 'node:path';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';import {OrderPolicyElement} from '../../../native-domain-app/packages/business.mjs';import {digest} from './pipeline.mjs';
const root=process.argv[2],read=p=>JSON.parse(fs.readFileSync(p)),sha=b=>createHash('sha256').update(b).digest('hex'),intake=read(join(root,'intake-receipt.json')),domain='commercial-order',d=intake.domains.find(x=>x.domain===domain).structural,p=join(root,domain),m=read(join(p,'manifest.json'));
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),intake.root.sha256);assert.equal(sha(fs.readFileSync(join(p,'manifest.json'))),d.manifestSHA256);
for(const n of ['inputs.json','references.json','host-worlds.json']){const b=fs.readFileSync(join(p,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const rows=new Map(read(join(p,'inputs.json')).map(r=>[r.id,r])),refs=new Map(read(join(p,'references.json')).map(r=>[r.id,r])),worlds=read(join(p,'host-worlds.json')),priorPath=new URL('gemini-b004-native-commercial-order.json',import.meta.url),prior=read(priorPath),bad=prior.outcomes.filter(x=>x.comparison==='EXECUTION_ERROR');
assert.equal(bad.length,12);assert.equal(prior.counts.MATCH,488);const outcomes=[];
// Resolve only known policy names via the existing allowlist. Unknown names
// denote no policy content, not a path, and are passed as null to the native element.
const missingPolicy=name=>{assert(typeof name==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(name)&&!['normal','strict'].includes(name),'NOT_MISSING_POLICY');return null};
for(const v of bad){
 const row=rows.get(v.id),ref=refs.get(v.id),q=row.task.request,w=worlds[v.id];assert.equal(row.split,'train');assert.equal(row.hostScope,'fixture');assert.equal(digest(row),v.caseDigest);assert.equal(digest(ref),v.referenceDigest);assert.equal(digest(w),v.worldDigest);assert.deepEqual(w,{});assert(Array.isArray(q.amounts)&&q.amounts.length<=64&&q.amounts.every(x=>Number.isSafeInteger(x)&&x>=0)&&Number.isSafeInteger(q.amounts.reduce((a,b)=>a+b,0)));
 const before=digest([row,w]),rule=missingPolicy(q.policy),result=await new StandardWorkflowSession({maxCalls:3,maxSteps:8,maxDepth:1}).run(root=>root.invokeOutcome(()=>new OrderPolicyElement().evaluate(rule,q.amounts)));
 assert.equal(digest([row,w]),before);
 const match=result.status===ref.expectedStatus&&result.reason?.code===ref.expectedReason&&!Object.hasOwn(result,'value');
 outcomes.push({id:v.id,family:v.family,caseDigest:v.caseDigest,referenceDigest:v.referenceDigest,worldDigest:v.worldDigest,previousComparison:v.comparison,policyName:q.policy,resolvedPolicy:'ABSENT_ALLOWLISTED_RESOLUTION',actualResult:result,match,sourceUnchanged:true})
}
let guards=0;for(const n of ['normal','strict','../draft','/etc/passwd','x'.repeat(65),'a.b',null,1]){assert.throws(()=>missingPolicy(n));guards++}
const receipt={schema:'dh-r55-gemini-b004-order-missing-policy/v1',status:'ACTUAL_MISSING_POLICY_NATIVE_SUPPLEMENT_NOT_SEALED',sourceReplaySHA256:sha(fs.readFileSync(priorPath)),manifestSHA256:d.manifestSHA256,priorMatched:488,previouslyNotExecuted:12,actualNativeExecutions:12,matched:outcomes.filter(x=>x.match).length,guards,sourceUnchanged:12,admitted:0,qualification:'NOT_QUALIFIED',outcomes};
fs.writeFileSync(new URL('gemini-b004-order-missing-policy.json',import.meta.url),JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify({...receipt,outcomes:undefined}));
