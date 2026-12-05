/** Actual installed SDK -> private generated variants -> separate clean installs and execution. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {cpSync,existsSync,mkdirSync,mkdtempSync,readFileSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {composeSdk} from './compose-sdk.mjs';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const sdk='@kaicreator/domain-harness',ext=n=>'@kaicreator/dh-ext-'+n;
const digest=(bytes,algorithm='sha256')=>createHash(algorithm).update(bytes).digest(algorithm==='sha512'?'base64':'hex');
export function verifySdkComposition({installed,archives,node=process.execPath,npmCli,env=process.env,artifactDir}){
 const work=mkdtempSync(join(tmpdir(),'dh-compose-witness-'));
 if(artifactDir)mkdirSync(artifactDir,{recursive:true});
 const pkg=n=>join(installed,'node_modules',n);
 const run=(exe,args,cwd)=>{
  const r=spawnSync(exe,args,{cwd,env:{...env,npm_config_ignore_scripts:'true'},encoding:'utf8',timeout:90000,maxBuffer:8*1024*1024,windowsHide:true});
  if(r.status!==0||r.error)throw Error('COMPOSE_EXEC_FAILED '+(r.stdout??'')+(r.stderr??''),{cause:r.error});
  return r.stdout.trim();
 };
 try{
  const profiles=[
   {name:'light',symbols:['HttpElement','CliElement','HttpLimits'],requested:[],available:[],source:`
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {existsSync} from 'node:fs';
import * as sdk from '@kaicreator/domain-harness';
assert.deepEqual(Object.keys(sdk).sort(),['CliElement','HttpElement']);
const limits:sdk.HttpLimits={requestBytes:1024,responseBytes:1024,timeoutMs:2000,allowTrustedHttp:true};
const server=createServer((_req,res)=>res.end('actual'));
await new Promise<void>(r=>server.listen(0,'127.0.0.1',r));
try{
 const port=(server.address() as {port:number}).port;
 assert.equal((await new sdk.HttpElement(limits).request({url:'http://127.0.0.1:'+port,method:'GET'})).body,'actual');
 assert.equal(await new sdk.CliElement().run(process.execPath,['-e','process.stdout.write("light")']),'light');
 for(const dep of ['@photostructure/sqlite','xstate','yaml'])assert.equal(existsSync('node_modules/'+dep),false);
}finally{await new Promise<void>(r=>server.close(()=>r()));}
console.log('LIGHT_ACTUAL_PASS');
`},
   {name:'remote-only',symbols:['StandardWorkflowSession','WorkflowEndpointElement','ExternalWorkflowElement','httpWorkflowTransport','HttpElement','WorkflowIdentity'],requested:[],available:[],source:`
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {existsSync} from 'node:fs';
import {StandardWorkflowSession,WorkflowEndpointElement,ExternalWorkflowElement,HttpElement,httpWorkflowTransport,type WorkflowIdentity} from '@kaicreator/domain-harness';
const identity:WorkflowIdentity={contract:'parts-cost/v1',revision:'r1',packagePin:'a'.repeat(64)};
const limits={maxCalls:4,maxSteps:6,maxDepth:1};
const endpoint=new WorkflowEndpointElement({identity,limits,authorize:q=>q.input===3,handle:async(input,root)=>root.invoke(()=>Number(input)*1200)});
const server=createServer(async(req,res)=>{
 try{const parts:Buffer[]=[];for await(const chunk of req)parts.push(Buffer.from(chunk));const result=await endpoint.handle(JSON.parse(Buffer.concat(parts).toString('utf8')));res.writeHead(200);res.end(JSON.stringify(result));}catch{res.writeHead(400);res.end();}
});
await new Promise<void>(r=>server.listen(0,'127.0.0.1',r));
try{
 const port=(server.address() as {port:number}).port;
 const http=new HttpElement({requestBytes:65536,responseBytes:65536,timeoutMs:2000,allowTrustedHttp:true});
 const external=new ExternalWorkflowElement(identity,httpWorkflowTransport(http,'http://127.0.0.1:'+port));
 const result=await new StandardWorkflowSession(limits).run(root=>external.invoke(root,3,()=>true,(value,reply)=>value===3600&&reply.childRun!==root.runId&&reply.childScope!==root.scopeId));
 assert.equal(result.status,'COMPLETE');if(result.status==='COMPLETE')assert.equal(result.value,3600);
 assert.equal(existsSync('node_modules/@kaicreator/dh-ext-network'),false);
 assert.equal(existsSync('node_modules/@photostructure/sqlite'),false);
}finally{await new Promise<void>(r=>server.close(()=>r()));}
console.log('REMOTE_ONLY_ACTUAL_PASS');
`},
   {name:'workflow',symbols:['StandardWorkflowSession','WorkflowEndpointElement','ExternalWorkflowElement','httpWorkflowTransport','HttpElement'],requested:[ext('network'),ext('solver'),ext('asset')],available:[ext('data')],source:`
import assert from 'node:assert/strict';
import {existsSync} from 'node:fs';
import {StandardWorkflowSession,type StandardWorkflowOutcome} from '@kaicreator/domain-harness';
import {solveAssignment} from '@kaicreator/dh-ext-solver';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {ExternalWorkflowElement,WorkflowEndpointElement,httpWorkflowTransport} from '@kaicreator/domain-harness';
import {IpcElement,ipcWorkflowTransport} from '@kaicreator/dh-ext-network';
const result:StandardWorkflowOutcome<unknown>=await new StandardWorkflowSession({maxCalls:3,maxSteps:4,maxDepth:1}).run(root=>root.child(0,child=>child.invokeOutcome(()=>solveAssignment([{id:'a',options:[{resource:'x',cost:2}]},{id:'b',options:[{resource:'y',cost:3}]}],{maxTransitions:100,timeoutMs:1000}))));
assert.equal(result.status,'COMPLETE');if(result.status==='COMPLETE')assert.deepEqual(result.value,{assignments:{a:'x',b:'y'},cost:5});
for(const v of [ExternalWorkflowElement,WorkflowEndpointElement,ipcWorkflowTransport,httpWorkflowTransport,IpcElement])assert.equal(typeof v,'function');
assert.equal(existsSync('node_modules/@photostructure/sqlite'),false);
const dir=await mkdtemp(join(tmpdir(),'dh-compose-asset-'));
try{
 const asset={id:'parts',revision:'r1',rootContract:'parts/v1',sourceRef:'source-r1',content:{cost:1200}};
 const store=new CandidateAssetElement<{cost:number}>(dir,'parts/v1');
 const ref=await store.store(asset);
 assert.equal(ref,contentFingerprint(asset,65536));
 assert.equal((await store.read(ref)).content.cost,1200);
}finally{await rm(dir,{recursive:true,force:true});}
console.log('WORKFLOW_COMBINATION_ACTUAL_PASS');
`}
  ];
  const results=[];
  for(const profile of profiles){
   const dir=join(work,profile.name),variant=join(work,profile.name+'-sdk');mkdirSync(dir);
   const composition=composeSdk({sdkDir:pkg(sdk),extDirs:profile.requested.map(pkg),availableExtDirs:profile.available.map(pkg),symbols:profile.symbols,output:variant});
   assert.ok(composition.retainedDistFiles<composition.fullDistFiles&&composition.retainedDistBytes<composition.fullDistBytes);
   assert.ok(!Object.hasOwn(composition.dependencies,'@photostructure/sqlite'));
   if(profile.name==='light')assert.deepEqual(composition.dependencies,{});
   else if(profile.name==='workflow')assert.deepEqual(composition.extPackages,[ext('asset'),ext('data'),ext('network'),ext('solver')]);
   else assert.deepEqual(composition.extPackages,[]);
   const packed=JSON.parse(run(node,[npmCli,'pack',variant,'--ignore-scripts','--json','--pack-destination',dir],dir))[0];
   const bytes=readFileSync(join(dir,packed.filename)),sha256=digest(bytes),file=join(dir,sha256.slice(0,16)+'-'+packed.filename);cpSync(join(dir,packed.filename),file);
   const selected={[sdk]:{file,integrity:'sha512-'+digest(bytes,'sha512')},...Object.fromEntries(composition.extPackages.map(n=>[n,archives[n]]))};
   for(const [name,p] of Object.entries(selected))assert.ok(p&&existsSync(p.file)&&p.integrity,'COMPOSE_ARCHIVE_MISSING:'+name);
   writeFileSync(join(dir,'package.json'),JSON.stringify({name:'dh-'+profile.name,version:'1.0.0',private:true,type:'module',dependencies:Object.fromEntries(Object.entries(selected).map(([n,p])=>[n,'file:'+p.file]))}));
   run(node,[npmCli,'install','--package-lock-only','--ignore-scripts','--no-audit','--no-fund'],dir);
   run(node,[npmCli,'ci','--ignore-scripts','--no-audit','--no-fund'],dir);
   const lock=JSON.parse(readFileSync(join(dir,'package-lock.json'),'utf8'));
   for(const [n,p] of Object.entries(selected))assert.equal(lock.packages['node_modules/'+n].integrity,p.integrity);
   const actual=JSON.parse(readFileSync(join(dir,'node_modules',sdk,'composition.json'),'utf8'));
   assert.deepEqual(actual,composition);
   assert.equal(JSON.parse(readFileSync(join(dir,'node_modules',sdk,'package.json'),'utf8')).private,true);
   writeFileSync(join(dir,'consumer.ts'),profile.source);
   writeFileSync(join(dir,'tsconfig.json'),JSON.stringify({compilerOptions:{target:'ES2022',module:'NodeNext',moduleResolution:'NodeNext',strict:true,exactOptionalPropertyTypes:true,noUncheckedIndexedAccess:true,skipLibCheck:false,types:['node'],typeRoots:[join(root,'node_modules/@types')],outDir:'dist'},files:['consumer.ts']}));
   run(process.execPath,[join(root,'node_modules/typescript/bin/tsc'),'--pretty','false','-p','tsconfig.json'],dir);
   assert.match(run(node,['dist/consumer.js'],dir),/ACTUAL_PASS/u);
   if(profile.name==='workflow'){
    const witness=join(root,'examples/qualification/workflow-interaction');
    for(const f of ['host.mjs','verify.mjs'])cpSync(join(witness,f),join(dir,f));
    assert.match(run(node,['verify.mjs'],dir),/WORKFLOW_INTERACTION_LOCAL_PASS/u);
   }
   if(artifactDir){
    const target=join(artifactDir,profile.name);mkdirSync(target);
    cpSync(file,join(target,packed.filename));
    writeFileSync(join(target,'pack.json'),JSON.stringify([packed],null,2)+'\n');
    writeFileSync(join(target,'composition.json'),JSON.stringify(composition,null,2)+'\n');
   }
   results.push({name:profile.name,sha256,tarballBytes:bytes.length,composition});
  }
  return {status:'SDK_COMPOSITION_ACTUAL_PASS',profiles:results};
 }finally{rmSync(work,{recursive:true,force:true});}
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const config=JSON.parse(readFileSync(process.argv[2],'utf8'));console.log(JSON.stringify(verifySdkComposition(config),null,2));
}
