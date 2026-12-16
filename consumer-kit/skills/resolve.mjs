// Resolve construction/leaf Skills strictly from the selected installed consumer.
import assert from 'node:assert/strict';
import {readFileSync,realpathSync,existsSync} from 'node:fs';
import {join,resolve,dirname,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
const dir=dirname(fileURLToPath(import.meta.url)),json=p=>JSON.parse(readFileSync(p,'utf8')),index=json(join(dir,'index.json'));
const sha=b=>createHash('sha256').update(b).digest('hex');
export function resolveConstruction(project,id,symbol){
 const e=index.entries.find(x=>x.id===id);
 if(!e)return {status:'UNKNOWN_CONSTRUCTION_SKILL'};
 const root=realpathSync(project),path=realpathSync(join(dir,e.path));
 assert(path.startsWith(dir+sep));assert.equal(sha(readFileSync(path)),e.sha256);
 const candidates=symbol?e.components.filter(x=>x.symbol===symbol):e.components;
 if(!candidates.length)return {status:'UNKNOWN_COMPONENT_FOR_SKILL',id};
 const components=candidates.map(c=>{
  const candidate=join(root,'node_modules',c.package);
  if(!existsSync(candidate))return {...c,status:'PACKAGE_UNAVAILABLE'};
  const pkg=realpathSync(candidate);assert(pkg.startsWith(root+sep+'node_modules'+sep),'WORKSPACE_FALLBACK');
  const manifest=json(join(pkg,'package.json'));assert.equal(manifest.name,c.package);assert.equal(manifest.version,index.version,'PACKAGE_VERSION_MISMATCH');
  const leaf=realpathSync(join(pkg,c.installedPath));assert(leaf.startsWith(pkg+sep),'INVALID_SKILL_PATH');
  const bytes=readFileSync(leaf);assert.equal(sha(bytes),c.sha256,'SKILL_DIGEST_MISMATCH');
  const text=bytes.toString('utf8');assert(text.startsWith('---\nname: '+c.skillId+'\n'));
  return {...c,status:'FOUND',path:leaf,text};
 });
 return {status:components.every(x=>x.status==='FOUND')?'FOUND':'PARTIAL',id,path,components};
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
 const [project,id,...args]=process.argv.slice(2),at=args.indexOf('--component'),read=args.includes('--read');
 assert(project&&id&&(!read||at>=0),'usage: resolve.mjs project skill-id [--component symbol [--read]]');
 if(at>=0)assert(args[at+1],'missing component');
 const r=resolveConstruction(project,id,at<0?undefined:args[at+1]);
 console.log(JSON.stringify(r,(k,v)=>k==='text'&&!read?undefined:v,2));
 if(r.status!=='FOUND')process.exitCode=1;
}
