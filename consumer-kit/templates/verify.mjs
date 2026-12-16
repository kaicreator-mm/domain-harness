// Run independent template generation and consumer verification in a temporary directory.
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync,writeFileSync,cpSync,existsSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join,resolve,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
const dir=dirname(fileURLToPath(import.meta.url));
const [bundle,assets,...opts]=process.argv.slice(2);
assert(bundle&&assets&&opts.every(x=>x==='--offline'),'usage: verify.mjs bundle exact-replay-directory [--offline]');
const offline=opts.includes('--offline'),base=mkdtempSync(join(tmpdir(),'dh-templates-')),rows=[];
const run=(cmd,args,cwd=base)=>spawnSync(cmd,args,{cwd,encoding:'utf8',shell:process.platform==='win32'&&cmd==='npm.cmd',maxBuffer:1024*1024});
const npm=process.platform==='win32'?'npm.cmd':'npm';
function good(cmd,args,cwd){const r=run(cmd,args,cwd);assert.equal(r.status,0,r.stdout+'\n'+r.stderr);return r.stdout;}
const json=p=>JSON.parse(readFileSync(p,'utf8'));
const init=(profile,dest,replay=assets)=>[join(dir,'init.mjs'),profile,resolve(bundle),dest,...(offline?['--offline']:[]),...(profile==='evolution'?['--assets',resolve(replay)]:[])];
try{
 for(const [profile,count,tests] of [['minimal',1,4],['standard',5,5],['evolution',6,6]]){
  const target=join(base,profile);
  good(process.execPath,init(profile,target));
  good(npm,['run','check:dependencies'],target);
  const output=good(npm,['test'],target);
  assert.match(output,new RegExp('(?:ℹ|#) pass '+tests+'(?:\\r?\\n|$)'));
  assert.match(output,/(?:ℹ|#) fail 0(?:\r?\n|$)/);
  const demo=JSON.parse(good(npm,['--silent','start'],target));
  const receipt=json(join(target,'distribution-receipt.json'));
  assert.equal(receipt.installed.length,count);assert.equal(demo.profile,profile);
  assert.equal(demo.quote.totalMinor,3750);
  assert.equal(Object.keys(json(join(target,'package.json')).dependencies).length,count);
  if(profile!=='minimal'){assert.equal(demo.maintenance.advisory.action,'PREVIEW_SCHEDULE');assert.equal(demo.solver.makespan,5);}
  if(profile==='evolution'){assert.equal(demo.adaptive.actualModelCalls,2);assert.equal(demo.adaptive.adopted,false);}
  rows.push({profile,packageCount:count,tests,demo});
 }
 const moved=join(base,'moved');cpSync(join(base,'standard'),moved,{recursive:true});rmSync(join(moved,'node_modules'),{recursive:true,force:true});
 good(npm,['run','check:dependencies'],moved);
 good(npm,['ci','--ignore-scripts','--no-audit','--no-fund',...(offline?['--offline']:[])],moved);
 assert.equal(JSON.parse(good(npm,['--silent','start'],moved)).solver.makespan,5);
 assert.equal(readFileSync(join(moved,'package-lock.json'),'utf8'),readFileSync(join(base,'standard/package-lock.json'),'utf8'));
 const negatives=[];
 const fail=(name,args,target)=>{const r=run(process.execPath,args);assert.notEqual(r.status,0,name);if(target)assert(!existsSync(target),name);negatives.push(name);};
 fail('unknown profile',init('unknown',join(base,'unknown')),join(base,'unknown'));
 fail('existing destination',init('minimal',join(base,'minimal')));
 const corrupted=join(base,'corrupt');cpSync(resolve(assets),corrupted,{recursive:true});
 writeFileSync(join(corrupted,'model.json'),'{}');
 fail('replay digest mismatch',init('evolution',join(base,'wrong-replay'),corrupted),join(base,'wrong-replay'));
 const vendor=Object.values(json(join(moved,'package.json')).dependencies)[0].slice(5);rmSync(join(moved,vendor));
 assert.notEqual(run(npm,['run','check:dependencies'],moved).status,0);negatives.push('missing exact vendor rejected before CI install');
 console.log(JSON.stringify({status:'DOMAIN_TEMPLATES_PASS',profiles:rows,tests:rows.reduce((n,x)=>n+x.tests,0),relocatedReinstall:true,negativeCases:negatives,actualLlmStudy:false,woodpeckerExecuted:false},null,2));
}finally{rmSync(base,{recursive:true,force:true});}
