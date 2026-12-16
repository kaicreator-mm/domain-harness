// Before reinstall/CI: exact local package archive checks, no registry or workspace fallback.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join,dirname,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
const root=resolve(dirname(fileURLToPath(import.meta.url)),'..'),json=p=>JSON.parse(readFileSync(join(root,p)));
const m=json('.harness/distribution/manifest.json'),p=json('package.json'),l=json('package-lock.json');
assert.deepEqual(p.dependencies,l.packages[''].dependencies);
for(const [name,spec] of Object.entries(p.dependencies)){
 const a=m.packages.find(x=>x.name===name);assert(a);assert.equal(spec,'file:vendor/'+a.filename);
 const b=readFileSync(join(root,'vendor',a.filename));assert.equal(createHash('sha256').update(b).digest('hex'),a.sha256);assert.equal(createHash('sha512').update(b).digest('base64'),a.integrity.slice(7));
 const lock=l.packages['node_modules/'+name];assert.equal(lock.version,a.version);assert.equal(lock.integrity,a.integrity);assert.equal(lock.resolved,spec);
 for(const [dep,v] of Object.entries(a.dependencies))if(dep.startsWith('@kaicreator/'))assert.equal(l.packages['node_modules/'+dep].version,v);
}
console.log('TEMPLATE_DEPENDENCY_CHECK_PASS');
