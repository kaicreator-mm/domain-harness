import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,readdirSync,statSync,realpathSync,existsSync} from 'node:fs';
import {dirname,join,relative} from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
const here=dirname(fileURLToPath(import.meta.url)),solverPath=process.argv[2];
const source=readFileSync('r5-dm1-target-prepare.mjs','utf8');
const prefix=source.slice(source.indexOf('const hash='),source.indexOf("assert.equal(target.node"));
const code=prefix+'\nexport {target,digest,filePins};';
// Same target inventory algorithm, without fixture/model/other scope execution.
const mod=await import('data:text/javascript;base64,'+Buffer.from(
 "import {readFileSync,readdirSync,statSync,realpathSync,existsSync} from 'node:fs';import {dirname,join,relative} from 'node:path';import {createHash} from 'node:crypto';import {createRequire} from 'node:module';import {fileURLToPath} from 'node:url';\n"+
 'const here='+JSON.stringify(here)+',solverPath='+JSON.stringify(solverPath)+';\n'+code.replace("import.meta.resolve('@kaicreator/domain-harness')",JSON.stringify(import.meta.resolve('@kaicreator/domain-harness')))
).toString('base64'));
const historical=JSON.parse(readFileSync('r5-dm1-target-preparation-receipt.json')).report;
const original=JSON.parse(readFileSync('r5-dm1-m05b-scope-preparation.json')).original.identity;
assert.deepEqual(mod.target,historical.target);
const files=mod.filePins(original.files.map(x=>x.path));
assert.deepEqual(files,original.files);
assert.equal(mod.digest(original.routeManifest),original.routeManifestDigest);
assert.equal(mod.digest({schema:'R4 structured 28-feature projection',featureSource:files[3].sha256,guardSource:files[2].sha256}),original.projectionSchemaAdapterDigest);
assert.equal(mod.digest({target:mod.target,files,route:original.routeManifest}),original.runtimeRepresentationDigest);
writeFileSync('target-identity-diagnostic.json',JSON.stringify({status:'TARGET_IDENTITY_BYTE_EXACT',target:mod.target,identity:original,fixtureReexecuted:false,independentTestRead:false},null,2)+'\n');
console.log(JSON.stringify({status:'TARGET_IDENTITY_BYTE_EXACT',packages:mod.target.packages.length,files:files.length,runtimeRepresentationDigest:original.runtimeRepresentationDigest}));
