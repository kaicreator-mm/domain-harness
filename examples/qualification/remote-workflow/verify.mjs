import assert from 'node:assert/strict';
import {hostname} from 'node:os';
import {SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {runRemoteQuote,validateResponse,isbn} from './protocol.mjs';
const {DH_REMOTE_URL:url,DH_REMOTE_TOKEN:token,DH_PACK_PIN:pin,DH_REMOTE_HOST:expectedHost}=process.env;
const localOnly=process.env.DH_LOCAL_PROTOCOL_ONLY==='1';
assert.ok(url&&token&&pin&&expectedHost&&(localOnly?expectedHost===hostname():expectedHost!==hostname()));
const db=new SQLiteDatabaseElement(':memory:');
db.transaction(tx=>{tx.run('CREATE TABLE prices (cents INTEGER)',[]);tx.run('INSERT INTO prices VALUES (?)',[1200]);});
const readCurrent=()=>db.select('SELECT cents FROM prices',[],2)[0].cents;
const input={isbn,quantity:3,budgetCents:5000,priceRevision:'price-v1'};
const requests=[],responses=[];
const base={url,token,pin,expectedHost,input,readCurrent,onRequest:q=>requests.push(q),onResponse:r=>responses.push(r)};
try{
  const out=await runRemoteQuote(base);
  assert.equal(out.status,'COMPLETE');assert.equal(out.value.result.totalCents,3600);
  assert.equal(requests.length,1);assert.equal(responses.length,1);
  const r=responses[0],q=requests[0];
  assert.notEqual(r.remoteRun,q.parentRun);
  assert.equal(validateResponse({...r,correlation:'foreign'},q,expectedHost,1200).status,'UNKNOWN');
  assert.equal(validateResponse({...r,remoteHost:'foreign'},q,expectedHost,1200).status,'UNKNOWN');
  assert.equal(validateResponse({...r,result:{...r.result,totalCents:1}},q,expectedHost,1200).status,'UNKNOWN');
  const denied=await runRemoteQuote({...base,token:'wrong-token'});
  assert.equal(denied.status,'REJECT');
  db.transaction(tx=>tx.run('UPDATE prices SET cents=?',[1300]));
  const stale=await runRemoteQuote(base);
  assert.equal(stale.status,'UNKNOWN');
  const unavailable=await runRemoteQuote({...base,url:'http://127.0.0.1:1/quote'});
  assert.equal(unavailable.status,'UNKNOWN');
  assert.equal(requests.length,4);
  console.log(JSON.stringify({status:localOnly?'LOCAL_PROTOCOL_TWO_PROCESS_PASS':'TWO_HOST_REMOTE_WORKFLOW_PASS_SCOPED',localHost:hostname(),remoteHost:expectedHost,node:process.version,packagePin:pin,
    actualResult:r,actualRemoteCalls:3,unavailableAttempts:1,foreignCorrelationDenied:true,foreignHostDenied:true,wrongTotalDenied:true,
    authorizationDenied:denied.status,changedFacts:stale.status,unavailable:unavailable.status,requests:requests.map(q=>({correlation:q.correlation,parentRun:q.parentRun,parentScope:q.parentScope})),effects:0}));
}finally{db.close();}
