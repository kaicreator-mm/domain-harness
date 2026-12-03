import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { join } from 'node:path';
import { createServer } from 'node:http';
import { InteractionElement, SQLiteDatabaseElement, ModelElement } from '@kaicreator/domain-harness';
import type { WorkflowObservation, ExecutionFlowSnapshot } from '@kaicreator/domain-harness';
import { runCatalogReasoning } from './catalog-reasoning.js';
import type { CatalogDiagnosticManifest } from './catalog-diagnostic-manifest.js';
import { catalogReservation } from './catalog-reservation.js';
import { demoIsbn as isbn, demoOlder as older, demoRevision as revision, demoModel, openCatalogDemo } from './catalog-demo-environment.js';

const protocol = process.argv[2] ?? 'native';
const scenario = process.argv[3] ?? 'approve';
const topology = process.argv[4] ?? 'replace';
if(topology!=='fixed'&&topology!=='replace'&&topology!=='skip')throw Error('INVALID_TOPOLOGY');
if (!['approve','decline','stale','revoked'].includes(scenario)) throw Error('INVALID_SCENARIO');
if (protocol !== 'native' && protocol !== 'openai-chat' && protocol !== 'anthropic-messages') throw Error('INVALID_PROTOCOL');
// 可重复的本地协议见证；不代表商业模型质量或凭据资格。
const fixture = process.env.DH_CATALOG_FIXTURE_MODEL === '1' && protocol === 'openai-chat';
const segment=(text:string,start:string,end:string):string=>{
  const begin=text.indexOf(start);
  if(begin<0)throw Error('FIXTURE_PROMPT_START');
  const at=begin+start.length,stop=text.indexOf(end,at);
  if(stop<0)throw Error('FIXTURE_PROMPT_END');
  return text.slice(at,stop);
};
const wire = fixture ? createServer((req,res) => {void (async()=>{
  let raw='';for await(const chunk of req)raw+=String(chunk);
  const body=JSON.parse(raw), last=body.messages.at(-1);
  let message:Record<string,unknown>,finish='stop';
  if(last.role==='tool'){
    const reply=JSON.parse(last.content);
    message={role:'assistant',content:JSON.stringify(reply.value)};
  }else if(String(last.content).startsWith('Preview the confirmed order')||String(last.content).startsWith('Resolve the read-only preview intent.')){
    if(String(last.content).startsWith('Resolve the read-only preview intent.'))assert.equal(JSON.parse(segment(String(last.content),'User request: ','. If it means')),'What would the changed order cost?');
    const request=JSON.parse(segment(String(last.content),'exactly these arguments: ','. After receiving'));
    message={role:'assistant',content:null,tool_calls:[{id:'catalog-fixture-call',type:'function',function:{name:'catalog_preview',arguments:JSON.stringify(request)}}]};
    finish='tool_calls';
  }else{
    const prompt=String(last.content);
    const metadata=JSON.parse(segment(prompt,'Copy metadata exactly: ','. Current confirmed'));
    const source=segment(prompt,'Accepted source occurrence ID: ','.');
    const guard=segment(prompt,'Mandatory verification occurrence ID: ','.');
    const pending=segment(prompt,'Obsolete pending solver occurrence ID: ','.');
    const edits=[{kind:'insert',gap:'planning',node:{alias:'current-plan',capability:'catalog-plan',input:{value:{kind:'result',node:source,slot:'value'}}}},
      {kind:'rebind',node:guard,input:'value',to:{kind:'result',node:'current-plan',slot:'value'}},{kind:topology==='skip'?'skip':'remove',node:pending}];
    message={role:'assistant',content:JSON.stringify({...metadata,action:'continue',edits})};
  }
  res.setHeader('content-type','application/json');res.end(JSON.stringify({choices:[{message,finish_reason:finish}],usage:{prompt_tokens:20,completion_tokens:20,total_tokens:40}}));
})().catch(()=>{res.statusCode=500;res.end();});}) : undefined;
if(wire)await new Promise<void>(resolve=>wire.listen(0,'127.0.0.1',resolve));
const address=wire?.address();
const model = fixture&&address&&typeof address!=='string' ? new ModelElement({id:'catalog-local-fixture',model:'fixture-model',protocol:'openai-chat',
  endpoint:'http://127.0.0.1:'+address.port+'/v1/chat/completions',credential:()=> 'fixture-token',tokenField:'max_tokens',
  features:{tools:true,jsonSchema:false,toolsWithJsonSchema:false},limits:{requestBytes:32768,responseBytes:65536,maxOutputTokens:1024,timeoutMs:10000}}) : demoModel(protocol);
const env = await openCatalogDemo();
const { folder, database: db, owner, client: reservationClient, readback, catalog } = env;
try {
  const input = { isbn, revision, quantity:2, budgetCents:4000 };
  const events: WorkflowObservation[] = [];
  let flow:ExecutionFlowSnapshot|undefined;
  let diagnostic:CatalogDiagnosticManifest|undefined;
  let final:readonly WorkflowObservation[]=[];
  let prompts = 0;
  const interaction = new InteractionElement({ onPrompt: (p,actual) => {
    prompts++;
    setImmediate(() => actual.submit({ intentId:p.intentId, revision:p.revision, decisionKey:p.decisionKey, action:'submit', values:{ quantity:3 } }));
  }});
  let approvals = 0;
  const confirmation = new InteractionElement({ onPrompt: (p,actual) => {
    approvals++;
    assert.deepEqual(owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
    if (scenario === 'stale') db.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[1300,'shop-a',isbn]));
    if (scenario === 'revoked') env.revoke('book-a');
    setImmediate(() => actual.submit({intentId:p.intentId,revision:p.revision,decisionKey:p.decisionKey,action:'submit',values:{approve:scenario==='decline'?'no':'yes'}}));
  }});
  const outcome = await runCatalogReasoning(catalog,input,{ interaction, topology, previewIntent:model?'What would the changed order cost?':'preview', ...(model ? { model } : {}), current:()=>true, observe:event=>{ events.push(event); },dispositions:values=>{final=values;},executionFlow:values=>{flow=values;},
    ...(process.env.CI_COMMIT_SHA ? { packagePin:'git:'+process.env.CI_COMMIT_SHA } : {}), diagnostic:value=>{diagnostic=value;},
    reserve: (root,plan,request,options) => catalogReservation(catalog,reservationClient,{tenant:'shop-a',principal:'alice',inspect:r=>owner.inspect('shop-a',r),
      approve:g=>owner.approve(g),readback},confirmation,options)(root,plan,request) });
  if (scenario === "approve" && outcome.status !== "COMPLETE") console.error(JSON.stringify({status:outcome.status,code:outcome.reason.code,approvals,trace:events.map(e=>({kind:e.kind,action:"action" in e?e.action:null})),effects:owner.inspect("shop-a","book-a").effects}));
  assert.equal(approvals,1);
  assert.ok(diagnostic);
  const evidence=diagnostic as CatalogDiagnosticManifest;
  assert.equal(evidence.schemaVersion,'0.1');
  assert.equal(evidence.domainAppRef,'examples/native-domain-app/combined');
  assert.equal(evidence.packagePin,process.env.CI_COMMIT_SHA ? 'git:'+process.env.CI_COMMIT_SHA : undefined);
  assert.equal(evidence.businessOutcome.workflowStatus,outcome.status);
  assert.equal(evidence.businessOutcome.reservationOutcome,
    scenario==='approve'?'COMMITTED':scenario==='decline'?'DECLINED':scenario==='stale'?'STALE':'UNCONFIRMED');
  if(scenario!=='approve') assert.equal(evidence.businessOutcome.receiptRef,undefined);
  if(scenario==='decline'||scenario==='stale') assert.equal(evidence.businessOutcome.effectOutcome,'NONE');
  if(scenario==='revoked') assert.notEqual(evidence.businessOutcome.effectOutcome,'COMMITTED');
  assert.equal(evidence.businessOutcome.planValidation,'PASSED');
  assert.equal(evidence.execution.snapshotStatus,'complete');
  assert.equal(evidence.invocations.length,model?(topology==='fixed'?2:3):0);
  assert.equal(evidence.contextManifests.length,evidence.invocations.length);
  assert.ok(evidence.contextManifests.every(item=>item.semanticCompleteness==='UNKNOWN'&&item.omissionCoverage==='NOT_CAPTURED'));
  assert.equal(evidence.completeness.status,'PARTIAL');
  assert.ok(evidence.evidenceItems.some(item=>item.truthClass==='FACT'&&item.sourceRef==='WorkflowObservation/ExecutionFlowSnapshot'));
  assert.ok(evidence.lineage.some(edge=>edge.fromRef==='workflow:catalog-plan/value'&&edge.toRef==='workflow:catalog-verify/value'&&edge.status==='CONFIRMED'));
  assert.ok(evidence.lineage.some(edge=>edge.fromRef==='catalog-planIn/input'&&edge.status==='UNKNOWN'));
  if(model){
    assert.ok(evidence.assets.some(item=>item.assetKind==='Prompt'));
    assert.ok(evidence.assets.some(item=>item.assetKind==='ToolSchema'));
    assert.ok(evidence.invocations.every(invocation=>invocation.status==='COMPLETE'));
    assert.ok(evidence.invocations.every(invocation=>/^[a-f0-9]{64}$/.test(invocation.requestDigest)));
    assert.ok(evidence.invocations.every(invocation=>/^[a-f0-9]{64}$/.test(invocation.promptDigest)));
    assert.ok(evidence.invocations.every(invocation=>invocation.requestId&&invocation.observationRefs.length>0));
    assert.ok(evidence.invocations.some(invocation=>invocation.action==='continue'));
    assert.ok(evidence.toolExecutions.some(item=>item.phase==='tool-proposed'));
    assert.ok(evidence.toolExecutions.some(item=>item.phase==='tool-actual'&&item.outcomeStatus==='COMPLETE'));
    assert.ok(!JSON.stringify(evidence).includes(isbn));
    assert.ok(!JSON.stringify(evidence).includes('Read-only planning.'));
  }
  assert.ok(flow);const captured=flow as ExecutionFlowSnapshot;
  assert.equal(captured.status,'complete');
  const terminal=captured.records.find(r=>r.kind==='scope'&&r.phase==='closed'&&r.parentScopeId===undefined);
  assert.ok(terminal);assert.equal((terminal.metadata as {status?:string}).status,outcome.status);
  assert.ok(captured.records.some(r=>r.kind==='decision'&&r.phase==='feedback'));
  assert.ok(captured.records.some(r=>r.kind==='decision'&&r.phase==='verification'));
  assert.equal(captured.records.filter(r=>r.kind==='decision'&&r.phase==='tool-actual').length,model?1:0);
  assert.equal(captured.records.filter(r=>r.kind==='decision'&&r.phase==='tool-proposed').length,model?1:0);
  const verified=captured.records.find(r=>r.kind==='decision'&&r.phase==='verification'&&(r.metadata as {selected?:string}).selected==='catalog-verify');
  assert.ok(verified);const verifiedMetadata=verified.metadata as {occurrenceRef?:string;resultRef?:string;verification?:string};
  assert.equal(verifiedMetadata.verification,'authority-readback');
  assert.ok(verifiedMetadata.occurrenceRef);assert.equal(verifiedMetadata.resultRef,verifiedMetadata.occurrenceRef+'/value');
  assert.ok(captured.records.some(r=>r.kind==='node'&&r.phase==='disposition'&&(r.metadata as {instanceId?:string;acceptance?:string}).instanceId===verifiedMetadata.occurrenceRef&&(r.metadata as {acceptance?:string}).acceptance==='accepted'));
  const preview=captured.records.find(r=>r.kind==='decision'&&r.phase==='selected'&&(r.metadata as {rule?:string}).rule==='catalog-preview-intent');
  assert.ok(preview);
  const previewMetadata=preview.metadata as {reason?:string;selected?:string};
  assert.equal(previewMetadata.selected,model?'model-preview':'native-preview');
  assert.equal(previewMetadata.reason,model?'deterministic-preview-intent-unresolved':'native-preview-command-sufficient');
  if(model){
    const selected=captured.records.find(r=>r.kind==='model'&&r.phase==='selected'&&(r.metadata as {reason?:string}).reason===previewMetadata.reason);
    assert.ok(selected);assert.ok(selected.seq>preview.seq);
    const proposed=captured.records.find(r=>r.kind==='decision'&&r.phase==='tool-proposed')?.metadata as {requestRef?:string;occurrenceRef?:string;decisionRef?:string};
    const actual=captured.records.find(r=>r.kind==='decision'&&r.phase==='tool-actual')?.metadata as {requestRef?:string;occurrenceRef?:string;outcomeStatus?:string;decisionRef?:string};
    assert.ok(proposed.requestRef&&proposed.occurrenceRef);assert.equal(proposed.requestRef,actual.requestRef);assert.equal(proposed.occurrenceRef,actual.occurrenceRef);assert.equal(actual.outcomeStatus,'COMPLETE');assert.equal(proposed.decisionRef,String(preview.seq));assert.equal(actual.decisionRef,String(preview.seq));assert.equal((selected.metadata as {requestId?:string}).requestId,proposed.requestRef);
  }else assert.ok(captured.records.some(r=>r.kind==='model'&&r.phase==='not-needed'));
  if(topology!=='fixed'){
    const candidate=captured.records.find(r=>r.kind==='region'&&r.phase==='candidate');
    assert.ok(candidate);
    const metadata=candidate.metadata as {origin?:{source?:string;decisionSeq?:number;requestId?:string}};
    assert.equal(metadata.origin?.source,model?'model':'native');
    assert.ok(captured.records.some(r=>r.kind==='decision'&&r.phase==='selected'&&r.seq===metadata.origin?.decisionSeq));
    assert.ok(captured.records.some(r=>r.kind==='region'&&r.phase==='committed'&&JSON.stringify(r.metadata).includes('"candidateSeq":'+candidate.seq)));
  }
  // 从实际 initial/committed delta 还原结构，与实际节点裁定交叉检查；不把结构快照当业务值或权限。
  const graph=new Map<string,{definitionId:string}>();
  for(const r of captured.records){
    if(r.kind!=='region'||(r.phase!=='initial'&&r.phase!=='committed'))continue;
    const data=r.metadata as {structure:{upsert:readonly {instanceId:string;definitionId:string}[];removed:readonly string[];order:readonly string[]}};
    for(const id of data.structure.removed)graph.delete(id);
    for(const node of data.structure.upsert)graph.set(node.instanceId,node);
    assert.ok(data.structure.order.every(id=>graph.has(id)));
  }
  assert.equal(graph.get(verifiedMetadata.occurrenceRef)?.definitionId,'catalog-verify');
  console.log(JSON.stringify({status:'PASS_EXECUTION_FLOW_CONSUMER',protocol,fixture,records:captured.records.length,outcome:outcome.status,previewReason:previewMetadata.reason}));
  if (scenario !== 'approve') {
    assert.equal(outcome.status,scenario==='decline'?'REJECT':'UNKNOWN');
    assert.deepEqual(owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
    console.log(JSON.stringify({status:'PASS_CATALOG_RESERVATION_NEGATIVE',scenario,outcome:outcome.status,effects:0}));
  } else {
  if (outcome.status !== 'COMPLETE') {
    console.error(JSON.stringify({status:outcome.status,code:outcome.reason.code,trace:events.map(e=>({kind:e.kind,action:'action' in e?e.action:null}))}));
    throw Error('CATALOG_REASONING_NOT_COMPLETE');
  }
  assert.equal(outcome.value.initial.totalCents,2400);
  assert.equal(outcome.value.final.totalCents,3600);
  assert.equal(outcome.value.final.quantity,3);
  assert.ok(outcome.value.receipt);
  assert.equal(outcome.value.receipt.remaining,2);
  assert.equal(evidence.businessOutcome.effectOutcome,'COMMITTED');
  assert.equal(evidence.businessOutcome.receiptRef,outcome.value.receipt.id);
  assert.equal(outcome.value.receipt.version,1);
  assert.deepEqual(owner.inspect('shop-a','book-a'),{stock:2,version:1,effects:1});
  const receiptDb = new SQLiteDatabaseElement(join(folder,'inventory.sqlite'),{readOnly:true});
  try {
    const row = receiptDb.select<{reply:string}>('SELECT reply FROM attempts WHERE id=?',[outcome.value.receipt.id],1)[0];
    assert.deepEqual(JSON.parse(row!.reply),{status:'COMPLETE',value:outcome.value.receipt});
  } finally {receiptDb.close();}
  assert.deepEqual(outcome.value.final.predecessor,[older]);
  assert.deepEqual(outcome.value.final.comparable,[older]);
  assert.equal(prompts,1);
  assert.equal(new Set(events.map(e=>e.runId)).size,1);
  assert.equal(catalog.handled,model?3:2);
  const attempts = events.filter(e=>e.kind==='model'&&e.action==='result');
  assert.equal(attempts.length,model?(topology==='fixed'?2:3):0);
  const edits=events.filter(e=>e.kind==='region'&&e.action==='edit');
  assert.equal(edits.length,topology==='fixed'?0:1);
  const skipped=final.filter(e=>e.kind==='node'&&e.occurrence.definitionId==='catalog-plan'&&e.phase==='skip'&&!e.entered);
  assert.equal(skipped.length,topology==='skip'?1:0);
  assert.equal(final.filter(e=>e.kind==='node'&&e.occurrence.definitionId==='catalog-verify'&&e.phase==='disposition'&&e.acceptance==='accepted').length,1);
  db.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[1300,'shop-a',isbn]));
  assert.equal(catalog.verifyCurrent({...input,quantity:3},outcome.value.final).status,'REJECT');
  console.log(JSON.stringify({status:'PASS_CATALOG_REASONING_SLICE',protocol:protocol??'native',topology,skipped:skipped.length,prompts,oneRoot:true,initial:outcome.value.initial.totalCents,final:outcome.value.final.totalCents,quantity:outcome.value.final.quantity,actualModelAttempts:attempts.length,stalePriceRejected:true,actualHost:true,actualEffects:1,receiptVerified:true,remaining:2}));
  }
  if (process.env.DH_CATALOG_DIAGNOSTIC_JSON === '1') {
    // This source is emitted only after the trusted local runner checks actual terminal outcome,
    // tool occurrences and authoritative inventory/receipt readback. It is not an imported bundle.
    const source = {
      packagePin: process.env.CI_COMMIT_SHA ? 'git:'+process.env.CI_COMMIT_SHA : undefined,
      manifestDigest: createHash('sha256').update(JSON.stringify(evidence)).digest('hex'),
      observationRefs: captured.records.map(r=>r.runId+'/'+r.scopeId+'/'+String(r.seq)),
      modelObservationRefs: events.filter(r=>r.kind==='model').map(r=>r.runId+'/'+r.scopeId+'/'+String(r.seq)),
      toolExecutions: captured.records.filter(r=>r.kind==='decision'&&(r.phase==='tool-proposed'||r.phase==='tool-actual')).map(r=>{
        const m=r.metadata as {requestRef?:string;occurrenceRef?:string;selected?:string;outcomeStatus?:string};
        return {decisionRef:r.runId+'/'+r.scopeId+'/'+String(r.seq),phase:r.phase,requestRef:m.requestRef,occurrenceRef:m.occurrenceRef,toolRef:m.selected,outcomeStatus:m.outcomeStatus};
      }),
      workflowStatus:outcome.status,
      effectOutcome:scenario==='approve'?'COMMITTED':scenario==='decline'||scenario==='stale'?'NONE':'UNKNOWN',
      receiptRef:outcome.status==='COMPLETE'?outcome.value.receipt?.id:undefined,
    };
    console.log(JSON.stringify({status:'CATALOG_DIAGNOSTIC_EVIDENCE',scenario,topology,manifest:evidence,source}));
  }
} finally { await env.close(); if(wire)await new Promise<void>(resolve=>{wire.close(()=>resolve());wire.closeAllConnections();}); }
