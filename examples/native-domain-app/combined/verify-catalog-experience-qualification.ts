/** A3 focused actual SQLite qualification controls, not live provider evidence. */
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { join } from 'node:path';
import { ClientWorkflowStoreElement, DurableRebindManifest } from '@kaicreator/domain-harness';
import type { DurableReply, MemoryScope, ModelRequest, TrustedHostPolicy } from '@kaicreator/domain-harness';
import { openCatalogDemo, demoIsbn, demoRevision } from './catalog-demo-environment.js';
import { digest, stable, previewDomain, previewKey, findPreview, savePreview } from './catalog-experience.js';
import type { PreviewQualification, VerifiedPreview } from './catalog-experience.js';

const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const allow=():DurableReply<void>=>({kind:'accepted',value:undefined});
const deny=():DurableReply<void>=>({kind:'rejected',code:'SCOPE_DENIED'});
const scope:MemoryScope={kind:'user',id:'alice'};
const demand={isbn:demoIsbn,revision:demoRevision,quantity:2,budgetCents:4000};
const request:ModelRequest={system:'Read-only price preview',input:[{role:'user',text:'What would two copies cost?'}],output:{kind:'text'},maxOutputTokens:128,requestKey:'qualification-preview',action:'initial',tools:[],reason:'qualification-control'};
const env=await openCatalogDemo();
const results:Record<string,string>={};
try{
  for(const scenario of ['unique','duplicate','incomplete','expired'] as const){
    const proofs=new Map<string,VerifiedPreview>();
    const pin=digest({fixture:'app-qualification',scenario});
    const q:PreviewQualification={packagePin:'qualification-package',domainPin:'catalog',workflowPin:'catalog-reasoning',policyPin:'read-only-policy',configuredProfileDigest:digest('profile'),appScope:'catalog/shop-a',memoryPin:pin,scope,
      currentFacts:d=>env.database.select('SELECT isbn,resource,price FROM books WHERE tenant=? AND revision=? AND isbn=?',['shop-a',d.revision,d.isbn],2)};
    const domain=previewDomain(pin,v=>stable(proofs.get(v.validationRef))===stable(v),()=>false);
    let now=Date.now();
    const owner={id:'qualification',hostId:'local-test',processId:process.pid,incarnationNonce:randomUUID()};
    const policy:TrustedHostPolicy={currentOwner:()=>owner,confirmContinuity:deny,confirmFormerStopped:deny,confirmExclusiveMaintenance:deny,verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'qualification-clock'}}),
      authorize:r=>r.action==='memory-read'||r.action==='memory-write'?r.scope.kind==='user'&&r.scope.id==='alice'?allow():deny():allow()};
    const store=take(ClientWorkflowStoreElement.open({path:join(env.folder,scenario+'.sqlite'),namespace:'qualification',storeId:'qualification-'+scenario,declarations:DurableRebindManifest.declare(r=>r.memory(domain)),policy},'create-new'));
    try{
      const memory=take(store.memory(domain));
      const key=previewKey(q,request,demand,'fixed');
      assert.ok(key);
      assert.equal(findPreview(memory,q,request,demand,'fixed',now).kind,'MISS');
      function add(index:number,match:boolean){
        // Fixture sources are explicitly independently declared by this test authority.
        // Distinct source refs with the same decision key exercise ambiguity.
        const source='fixture-validation-'+scenario+'-'+index;
        const p:VerifiedPreview={key:match?key!:digest({different:index}),summary:{isbn:demoIsbn,resource:'book-a',quantity:2,totalCents:2400},requestId:'fixture-request-'+index,responseId:'fixture-response-'+index,toolOccurrence:'fixture-tool-'+index,evidenceDigest:digest(source),validationRef:source};
        proofs.set(source,p);take(savePreview(memory,q,p,now+60000));
      }
      add(0,true);
      assert.equal(findPreview(memory,q,request,demand,'fixed',now).kind,'HIT');
      if(scenario==='unique'){
        assert.equal(findPreview(memory,{...q,configuredProfileDigest:digest('different-profile')},request,demand,'fixed',now).kind,'MISS');
        assert.equal(findPreview(memory,{...q,packagePin:'other-package'},request,demand,'fixed',now).kind,'MISS');
        assert.equal(findPreview(memory,{...q,currentFacts:()=>undefined},request,demand,'fixed',now).kind,'UNKNOWN');
        results.changedProfile='MISS';results.changedPackage='MISS';results.missingFacts='UNKNOWN';
      }
      if(scenario==='duplicate'){
        add(1,true);
        const page=take(memory.query('preview',{scope,limit:16,maxExamined:32}));
        assert.equal(page.records.filter(x=>x.value.key===key).length,2);
        assert.equal(page.complete,true);
        assert.equal(findPreview(memory,q,request,demand,'fixed',now).kind,'UNKNOWN');
        results.duplicate='UNKNOWN';
      }
      if(scenario==='incomplete'){
        for(let n=1;n<16;n++)add(n,false);
        const page=take(memory.query('preview',{scope,limit:16,maxExamined:32}));
        assert.equal(page.records.length,16);
        assert.equal(page.complete,false);assert.ok(page.nextCursor);
        assert.equal(findPreview(memory,q,request,demand,'fixed',now).kind,'UNKNOWN');
        results.incomplete='UNKNOWN';
      }
      if(scenario==='expired'){
        now+=60001;
        const outcome=findPreview(memory,q,request,demand,'fixed',now).kind;
        assert.notEqual(outcome,'HIT');
        assert.ok(['MISS','DENIED','UNKNOWN'].includes(outcome));
        results.expired=outcome;
      }
      assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
    }finally{take(store.close());}
  }
  console.log(JSON.stringify({status:'CATALOG_EXPERIENCE_A3_QUALIFICATION_PASS',actualSqlite:true,fixtureAuthority:true,modelCalls:0,effects:0,results}));
}finally{await env.close();}
