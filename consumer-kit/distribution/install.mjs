// Consumer-side immutable tarball installation; no registry publishing or workspace fallback.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync,copyFileSync,realpathSync,existsSync} from 'node:fs';
import {resolve,join,dirname,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
const dir=dirname(fileURLToPath(import.meta.url)),read=p=>JSON.parse(readFileSync(p,'utf8'));
const manifest=read(join(dir,'manifest.json')),baseline=read(join(dir,'lock-baseline.json'));
const sdk='@kaicreator/domain-harness',by=new Map(manifest.packages.map(x=>[x.name,x]));
const [bundleArg,destArg,...args]=process.argv.slice(2);
assert(bundleArg&&destArg,'usage: node install.mjs <extracted-bundle> <new-project-directory> [--offline] [--all | ext-name ...]');
assert.equal(manifest.packages.length,13);assert.equal(by.size,13);
const offline=args.includes('--offline'),all=args.includes('--all'),requested=args.filter(x=>x!=='--offline'&&x!=='--all');
assert(!all||requested.length===0,'--all cannot be mixed with package names');
const bundle=realpathSync(bundleArg),dest=resolve(destArg);
assert(!existsSync(dest),'destination must not exist; use separate directory for upgrade/rollback');
assert.equal(readFileSync(join(bundle,'manifest.json'),'utf8'),readFileSync(join(dir,'manifest.json'),'utf8'),'BUNDLE_MANIFEST_MISMATCH');
const selected=new Set();
function add(name){
 assert(by.has(name),'UNKNOWN_PACKAGE '+name);
 if(selected.has(name))return;
 selected.add(name);
 for(const [dep,version] of Object.entries(by.get(name).dependencies)){
  if(dep.startsWith('@kaicreator/')){assert.equal(by.get(dep)?.version,version);add(dep);}
 }
}
add(sdk);
for(const name of all?[...by.keys()]:requested.map(x=>x.startsWith('@')?x:'@kaicreator/dh-ext-'+x))add(name);
const rows=[...selected].sort().map(n=>by.get(n));
for(const p of rows){
 assert.equal(p.version,'0.11.11');
 assert(/^[a-z0-9-]+-0\.11\.11\.tgz$/.test(p.filename));
 const f=realpathSync(join(bundle,'packs',p.filename));assert(f.startsWith(bundle+sep+'packs'+sep));
 const b=readFileSync(f);assert.equal(b.length,p.bytes);assert.equal(createHash('sha256').update(b).digest('hex'),p.sha256);assert.equal('sha512-'+createHash('sha512').update(b).digest('base64'),p.integrity);
}
const dependencies=Object.fromEntries(rows.map(p=>[p.name,'file:vendor/'+p.filename]));
const pkg={name:'domain-harness-consumer',version:'1.0.0',private:true,type:'module',engines:{node:'>=22.12.0'},dependencies};
const lock=structuredClone(baseline);lock.name=pkg.name;lock.version=pkg.version;lock.packages['']={name:pkg.name,version:pkg.version,engines:pkg.engines,dependencies};
for(const k of Object.keys(lock.packages)){
 if(k.startsWith('node_modules/@kaicreator/')&&!k.includes('/node_modules/')){
  const n=k.slice('node_modules/'.length);
  if(!selected.has(n))delete lock.packages[k];
 }
}
for(const p of rows){const v=lock.packages['node_modules/'+p.name];assert.equal(v.version,p.version);assert.equal(v.integrity,p.integrity);assert.equal(v.resolved,dependencies[p.name]);}
mkdirSync(dest,{recursive:false});mkdirSync(join(dest,'vendor'));
for(const p of rows)copyFileSync(join(bundle,'packs',p.filename),join(dest,'vendor',p.filename));
writeFileSync(join(dest,'package.json'),JSON.stringify(pkg,null,2)+'\n');
writeFileSync(join(dest,'package-lock.json'),JSON.stringify(lock,null,2)+'\n');
const npmArgs=['ci','--ignore-scripts','--no-audit','--no-fund',...(offline?['--offline']:[])];
const result=spawnSync(process.platform==='win32'?'npm.cmd':'npm',npmArgs,{cwd:dest,stdio:'inherit',shell:process.platform==='win32'});
assert.equal(result.status,0,'NPM_CI_FAILED; inspect isolated destination; do not use partial install');
assert.deepEqual(read(join(dest,'package-lock.json')),lock,'LOCK_CHANGED');
const installed=[];
for(const p of rows){
 const path=realpathSync(join(dest,'node_modules',p.name));assert(path.startsWith(realpathSync(dest)+sep+'node_modules'+sep));
 const m=read(join(path,'package.json'));assert.equal(m.name,p.name);assert.equal(m.version,p.version);assert.deepEqual(Object.keys(m.exports),['.']);
 const root=join(path,p.name===sdk?'skills/domain-harness-spec':'');
 const index=read(join(root,p.name===sdk?'references/components/index.json':'skills/index.json'));assert.equal(index.entries.length,p.leafSkills);
 for(const x of index.entries)assert(existsSync(join(root,x.path)));
 installed.push({name:p.name,version:p.version,leafSkills:p.leafSkills});
}
writeFileSync(join(dest,'distribution-receipt.json'),JSON.stringify({status:'SDK_DISTRIBUTION_INSTALL_PASS',sourceHead:manifest.sdkSourceHead,requested,installed,offline,lockSha256:createHash('sha256').update(readFileSync(join(dest,'package-lock.json'))).digest('hex')},null,2)+'\n');
console.log('SDK_DISTRIBUTION_INSTALL_PASS',installed.map(x=>x.name).join(','));
