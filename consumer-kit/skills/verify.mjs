// Reproducible consumer-side checks. Usage: node verify.mjs <full-installed-project> <sdk-only-project>
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,cpSync,mkdirSync,mkdtempSync,rmSync} from 'node:fs';
import {resolve,join,dirname} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {resolveConstruction} from './resolve.mjs';
const [fullArg,sdkArg]=process.argv.slice(2);assert(fullArg&&sdkArg);
const full=resolve(fullArg),sdk=resolve(sdkArg);
const index=JSON.parse(readFileSync(join(dirname(fileURLToPath(import.meta.url)),'index.json')));
const rows=[];
for(const e of index.entries){
 const r=resolveConstruction(full,e.id);assert.equal(r.status,'FOUND');assert.equal(r.components.length,e.components.length);
 const one=resolveConstruction(full,e.id,e.components[0].symbol);assert.equal(one.status,'FOUND');assert.equal(one.components.length,1);
 const limited=resolveConstruction(sdk,e.id);assert(limited.components.every(x=>x.package==='@kaicreator/domain-harness'?x.status==='FOUND':x.status==='PACKAGE_UNAVAILABLE'));
 rows.push({id:e.id,links:r.components.length,selected:one.components[0].skillId,sdkOnly:limited.status,missingOptional:limited.components.filter(x=>x.status==='PACKAGE_UNAVAILABLE').length});
}
assert.equal(rows.length,10);assert.equal(resolveConstruction(full,'nonexistent').status,'UNKNOWN_CONSTRUCTION_SKILL');
assert.equal(resolveConstruction(full,'domain-analysis','ImaginaryElement').status,'UNKNOWN_COMPONENT_FOR_SKILL');
assert.equal(resolveConstruction(sdk,'model-specialization','createLinearModelElement').components[0].status,'PACKAGE_UNAVAILABLE');
const negative=mkdtempSync(join(tmpdir(),'dh-construction-negative-'));
try{
 const pkg=join(negative,'node_modules/@kaicreator/domain-harness');
 mkdirSync(dirname(pkg),{recursive:true});
 cpSync(join(full,'node_modules/@kaicreator/domain-harness'),pkg,{recursive:true});
 const manifest=join(pkg,'package.json'),m=JSON.parse(readFileSync(manifest));m.version='0.0.0';writeFileSync(manifest,JSON.stringify(m));
 assert.throws(()=>resolveConstruction(negative,'domain-analysis','readJson'),/PACKAGE_VERSION_MISMATCH/);
 m.version='0.11.11';writeFileSync(manifest,JSON.stringify(m));
 const leaf=index.entries.find(x=>x.id==='domain-analysis').components.find(x=>x.symbol==='readJson').installedPath;
 writeFileSync(join(pkg,leaf),'altered');
 assert.throws(()=>resolveConstruction(negative,'domain-analysis','readJson'),/SKILL_DIGEST_MISMATCH/);
}finally{rmSync(negative,{recursive:true,force:true});}
console.log(JSON.stringify({status:'CONSTRUCTION_SKILLS_EXTERNAL_PASS',skills:rows.length,componentLinks:rows.reduce((n,x)=>n+x.links,0),singleLeafSelections:rows.length,negativeCases:5,rows,workspaceFallback:false,llmBenchmark:false},null,2));
