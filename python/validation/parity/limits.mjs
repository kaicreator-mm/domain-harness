import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
const sdk = await import(pathToFileURL(join(process.argv[2], 'packages/domain-harness/dist/index.js')));
const { ClientWorkflowStoreElement, DurableRebindManifest } = sdk;
const manifest = DurableRebindManifest.declare(()=>{});
  const dir = mkdtempSync(join(tmpdir(),'dh-oracle-'));
  let known, store, canRead = true;
  const ok = ()=>({kind:'accepted', value:undefined});
  const opts = {
    path:join(dir,'oracle.db'), namespace:'test-app', storeId:'store-1', declarations:manifest,
    policy:{
      authorize:r=>r.action==='read'&&!canRead ? {kind:'rejected', code:'SCOPE_DENIED'} : ok(),
      currentOwner:()=>({id:'worker', hostId:'here', processId:process.pid, incarnationNonce:'first'}),
      confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?ok():{kind:'rejected',code:'RESTORE_UNPROVEN'},
      trustedNow:()=>({kind:'accepted',value:{wallMs:Date.now(),sourceId:'test'}}),
      verifyCurrentness:async()=>ok(), confirmExclusiveMaintenance:ok,
      confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_BUSY'}),
    }
  };
  const ids = new Map(), rows = [];
try {
  store = ClientWorkflowStoreElement.open(opts,'create-new').value;
  const allowed = store.inspectLimits();
  canRead = false;
  console.log(JSON.stringify([allowed,store.inspectLimits()]));
} finally {
  store?.close();
  rmSync(dir,{recursive:true,force:true});
}
