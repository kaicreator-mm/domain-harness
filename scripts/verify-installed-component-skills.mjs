/** Execute from a clean consumer directory after installing all 13 actual tarballs. */
import assert from 'node:assert/strict';
import {readFileSync,realpathSync,existsSync} from 'node:fs';
import {join,dirname,relative,sep,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
const consumer=realpathSync(process.cwd()),self=realpathSync(fileURLToPath(import.meta.url));
assert.equal(dirname(self),consumer,'RUN_FROM_EXTERNAL_CONSUMER');
const index=JSON.parse(readFileSync(process.argv[2],'utf8')),groups=new Map();
for(const e of index.entries){if(!groups.has(e.package))groups.set(e.package,[]);groups.get(e.package).push(e);}
assert.equal(groups.size,13);assert.equal(index.entries.length,115);
const sha=b=>createHash('sha256').update(b).digest('hex'),packages=[];
let linkCount=0,memberCount=0;
for(const [pkg,entries] of groups){
 const installed=realpathSync(join(consumer,'node_modules',pkg));assert(installed.startsWith(consumer+sep+'node_modules'+sep),'WORKSPACE_LINK');
 const resolved=realpathSync(fileURLToPath(import.meta.resolve(pkg)));assert(resolved.startsWith(installed+sep),'PACKAGE_ROOT_RESOLUTION');
 const m=JSON.parse(readFileSync(join(installed,'package.json'),'utf8'));assert.equal(m.version,'0.11.11');
 assert.deepEqual(Object.keys(m.exports),['.']);
 const actual=await import(pkg);assert.deepEqual(Object.keys(actual).sort(),entries.map(e=>e.symbol).sort(),'PUBLIC_RUNTIME_SURFACE '+pkg);
 const core=pkg==='@kaicreator/domain-harness',skillDir=core?'skills/domain-harness-spec/references/components':'skills';
 const localIndex=JSON.parse(readFileSync(join(installed,skillDir,'index.json'),'utf8'));
 assert.equal(localIndex.package,pkg);assert.deepEqual(localIndex.entries.map(x=>x.symbol).sort(),entries.map(e=>e.symbol).sort());
 assert(existsSync(join(installed,core?'skills/domain-harness-spec/SKILL.md':'SKILL.md')));
 for(const e of entries){
  const path=join(installed,e.installedPath),b=readFileSync(path),text=b.toString('utf8');
  assert.equal(sha(b),e.sha256,'INSTALLED_SKILL_BYTES '+e.symbol);
  assert(text.includes('name: '+e.skillId)&&text.includes(e.symbol)&&text.includes('0.11.11'));
  assert(existsSync(join(installed,e.declaration)),'DECLARATION_MISSING '+e.symbol);
  for(const x of e.members){assert(text.includes(x.name),'MEMBER_MISSING '+e.symbol+':'+x.name);memberCount++;}
  const row=localIndex.entries.find(x=>x.symbol===e.symbol);
  assert.equal(core?'skills/domain-harness-spec/'+row.path:row.path,e.installedPath);
  for(const ref of text.matchAll(/\]\(([^)\s]+)\)/gu)){
   if(/^https?:|^mailto:/i.test(ref[1]))continue;
   const target=resolve(dirname(path),decodeURIComponent(ref[1].split('#')[0]));assert(target.startsWith(installed+sep)&&existsSync(target),'INSTALLED_SKILL_LOCAL_LINK '+e.symbol+':'+ref[1]);linkCount++;
  }
  if(e.witness.local){
   const local=e.witness.path.includes('/references/examples/')?'skills/domain-harness-spec/references/examples/'+e.witness.path.split('/').at(-1):'skills/examples/'+e.witness.path.split('/').at(-1);
   assert.equal(sha(readFileSync(join(installed,local))),e.witness.sha256,'INSTALLED_WITNESS_BYTES');
  }
 }
 packages.push({package:pkg,version:m.version,values:entries.length,skills:entries.length,rootResolved:relative(consumer,resolved),router:true});
}
const examples=[['@kaicreator/dh-ext-model','roles.mjs','COMPONENT_ROLE_FIXTURE_PASS'],['@kaicreator/dh-ext-network','ipc-workflow.mjs','COMPONENT_IPC_TRANSPORT_PASS']];
for(const [pkg,file,expected] of examples){
 const script=join(consumer,'node_modules',pkg,'skills/examples',file);
 // Run the bundled example in the external consumer against the installed package roots.
 const output=execFileSync(process.execPath,[script],{cwd:consumer,encoding:'utf8',timeout:15000,maxBuffer:65536}).trim();assert.equal(output,expected);
}
assert.equal(memberCount,index.counts.publicMembers);
console.log(JSON.stringify({status:'INSTALLED_COMPONENT_SKILLS_PASS',packages,skills:115,publicMembers:memberCount,localLinks:linkCount,actualExamples:examples.map(x=>x[2]),sourceFallback:false,productionQualified:false},null,2));
