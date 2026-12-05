/** 原 O70-15 两领域的独立安装与实际初始/维护业务；使用已固定 SDK 归档，不重新打包。 */
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {cpSync,existsSync,mkdirSync,mkdtempSync,readFileSync,realpathSync,rmSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {dirname,join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..');
const node=resolve(process.env.DH_NATIVE_CONSUMER_NODE??process.execPath);
const npmCli=process.env.DH_NATIVE_CONSUMER_NPM_CLI??process.env.npm_execpath;
const packDir=process.env.DH_FINAL_PACK_DIR;
assert.ok(packDir&&npmCli&&existsSync(node)&&existsSync(npmCli),'ORIGINAL_DOMAIN_ENV');
assert.ok(process.env.DH_PYTHON,'ORIGINAL_DOMAIN_PYTHON_REQUIRED');
const pinned=JSON.parse(readFileSync(join(packDir,'pack-set.json'),'utf8'));
const sdk=pinned.packages.find(p=>p.name==='@kaicreator/domain-harness');
assert.ok(sdk&&/^[a-f0-9]{64}$/u.test(sdk.sha256));
const archive=resolve(packDir,sdk.filename);
assert.equal(createHash('sha256').update(readFileSync(archive)).digest('hex'),sdk.sha256);
const env={...process.env,npm_config_ignore_scripts:'true'};
delete env.NODE_OPTIONS;delete env.NODE_PATH;
const run=(step,exe,args,cwd,extra={})=>{
  const r=spawnSync(exe,args,{cwd,env:{...env,...extra},encoding:'utf8',timeout:180000,maxBuffer:8*1024*1024,windowsHide:true});
  if(r.error||r.status!==0){
    if(!['LOCK','INSTALL','TREE'].includes(step))console.error(((r.stdout??'')+'\n'+(r.stderr??'')).replaceAll(cwd,'<consumer>').split(/\r?\n/u).filter(v=>/Error:|AssertionError|error TS\d{4}:|ERR_MODULE_NOT_FOUND|CLI_/u.test(v)).slice(0,20).join('\n'));
    throw Error('ORIGINAL_'+step+'_FAILED exit='+r.status+' spawnCode='+(r.error?.code??'NONE'));
  }
  return r.stdout;
};
const work=mkdtempSync(join(tmpdir(),'dh-original-domains-'));
const results=[];
try{
  const runtime=JSON.parse(run('RUNTIME',node,['--input-type=module','-e','console.log(JSON.stringify({node:process.versions.node,platform:process.platform,arch:process.arch}))'],work));
  assert.equal(runtime.node,'22.12.0');
  for(const domain of ['media-archive','workshop']){
    const dir=join(work,domain);mkdirSync(dir);
    const original=join(root,'examples/qualification',domain);
    const pkg=JSON.parse(readFileSync(join(original,'package.json'),'utf8'));
    const direct={...pkg.dependencies,'@kaicreator/domain-harness':'file:'+archive};
    writeFileSync(join(dir,'package.json'),JSON.stringify({name:'dh-original-'+domain,version:'1.0.0',private:true,type:'module',dependencies:direct},null,2));
    run('LOCK',node,[npmCli,'install','--package-lock-only','--ignore-scripts','--no-audit','--no-fund'],dir);
    run('INSTALL',node,[npmCli,'ci','--ignore-scripts','--no-audit','--no-fund'],dir);
    const tree=JSON.parse(run('TREE',node,[npmCli,'ls','--all','--json'],dir));
    assert.deepEqual(Object.keys(tree.dependencies).sort(),Object.keys(direct).sort());
    const installed=join(dir,'node_modules','@kaicreator','domain-harness');
    assert.ok(!realpathSync(installed).startsWith(root));
    assert.equal(JSON.parse(readFileSync(join(installed,'package.json'),'utf8')).version,sdk.version);
    assert.equal(existsSync(join(dir,'node_modules','sharp')),domain==='media-archive');
    for(const name of ['dh-ext-data','dh-ext-model','dh-ext-solver'])assert.equal(existsSync(join(dir,'node_modules','@kaicreator',name)),false);
    cpSync(original,join(dir,'src',domain),{recursive:true,filter:p=>!/(?:^|[/\\])(?:node_modules|dist|evidence)(?:[/\\]|$)/u.test(p)});
    const config={compilerOptions:{target:'ES2022',module:'NodeNext',moduleResolution:'NodeNext',strict:true,skipLibCheck:false,
      types:['node'],typeRoots:[join(root,'node_modules/@types')],rootDir:'src',outDir:'dist'},
      files:['src/'+domain+'/verify.ts',...(domain==='media-archive'?['src/'+domain+'/host.ts']:[])]};
    writeFileSync(join(dir,'tsconfig.json'),JSON.stringify(config,null,2));
    run('TYPECHECK',process.execPath,[join(root,'node_modules/typescript/bin/tsc'),'--pretty','false','-p',join(dir,'tsconfig.json')],dir);
    if(domain==='workshop')cpSync(join(original,'solver.py'),join(dir,'solver.py'));
    const out=run('BUSINESS',node,['--unhandled-rejections=strict',join(dir,'dist',domain,'verify.js')],dir);
    const lines=out.trim().split(/\r?\n/u).map(l=>JSON.parse(l));
    const actual=lines.find(l=>l.status===(domain==='media-archive'?'MEDIA_PROBE_PASS':'WORKSHOP_PROBE_PASS'));
    assert.ok(actual);
    if(domain==='media-archive'){
      assert.equal(actual.archivedFilesVerified,4);assert.equal(actual.independentHost,true);
      assert.equal(actual.readbackWithoutWriteApproval,true);assert.equal(actual.stagingClean,true);
      assert.equal(actual.assets[0].output.width,320);assert.ok(actual.policyRevision);
    }else{
      assert.deepEqual(actual.referenceMakespans,[7,10]);assert.equal(actual.immutable,true);
      assert.equal(actual.baseline.makespan,7);assert.equal(actual.revision.makespan,10);
    }
    results.push({domain,directDependencies:Object.keys(direct),installedTypecheck:true,initialAndMaintenance:true,actual});
    console.log(JSON.stringify({domain,status:actual.status,initialAndMaintenance:true}));
  }
  const report={status:'ORIGINAL_TWO_DOMAINS_INSTALLED_PASS_SCOPED',sourceHead:pinned.sourceHead,sourceTree:pinned.sourceTree,runtime,sdkSha256:sdk.sha256,domains:results};
  if(process.env.DH_ORIGINAL_DOMAINS_OUT)writeFileSync(process.env.DH_ORIGINAL_DOMAINS_OUT,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify(report));
}finally{if(process.env.DH_ORIGINAL_KEEP==='1')console.error('ORIGINAL_DOMAIN_EVIDENCE_DIR='+work);else rmSync(work,{recursive:true,force:true});}
