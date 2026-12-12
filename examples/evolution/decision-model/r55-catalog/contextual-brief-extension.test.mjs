import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {compileContextualArtifact,renderContextualBrief,visibleWitnessCandidates} from './contextual-brief-extension.mjs';
import {compileProposal,compileArtifact} from './matched-continuation-v2.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex'),read=p=>JSON.parse(fs.readFileSync(p)),root=process.argv[2],g=new URL('../r55-domain-pipeline/',import.meta.url),p=root+'/catalog/',m=read(p+'manifest.json'),intake=read(root+'/intake-receipt.json'),native=read(new URL('gemini-b004-catalog-native-replay.json',g)),screen=read(new URL('gemini-b004-catalog-compatibility.json',g));
assert.equal(sha(fs.readFileSync(root+'/manifest.json')),intake.root.sha256);
assert.equal(sha(fs.readFileSync(p+'manifest.json')),native.manifestSHA256);assert.equal(native.manifestSHA256,screen.manifestSHA256);
for(const n of ['inputs.json','references.json','decision-supervision.json']){const b=fs.readFileSync(p+n);assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const inputs=new Map(read(p+'inputs.json').map(r=>[r.id,r])),refs=new Map(read(p+'references.json').map(r=>[r.id,r])),hosts=new Map(native.outcomes.map(r=>[r.id,r]));
const cases=[],holds=[];let guards=0;
for(const [k,ids] of Object.entries(screen.gaps)){
 const kind=k.startsWith('LARGER_')?'COMPARE_SEPARATE_ALLOWANCES':'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED';
 for(const id of ids){
  const r=inputs.get(id),ref=refs.get(id),n=hosts.get(id);assert.equal(r.split,'train');assert.equal(n.caseDigest,digest(r));assert.equal(n.referenceDigest,digest(ref));assert.equal(n.comparison,'MATCH_NATIVE_FACTS_AND_ARITHMETIC');assert(n.host);
  const proposal=ref.expectedProposal,prepared=compileProposal(r.task,proposal),base=n.artifact,draft={kind:'ADVISE',claims:base.evidence.map(e=>({requestId:e.requestId,facts:e.facts})),derived:base.derived,next:base.next};
  assert.deepEqual(compileArtifact(r.task,prepared,n.host,draft),base);
  const ws=visibleWitnessCandidates(r.task,kind);
  if(ws.length!==1){holds.push({id,kind,reason:'NO_UNIQUE_LITERAL_WITNESS'});continue}
  const x={kind,quote:ws[0]};
  const art=compileContextualArtifact(r.task,proposal,n.host,draft,x),brief=renderContextualBrief(r.task,proposal,n.host,art);
  assert.deepEqual(art.base,base);assert.equal(art.authority,'NONE');assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');
  assert.equal(brief.lines.filter(a=>a.key==='context:'+kind).length,1);assert.equal(brief.lines.at(-1).key,'scope');
  for(const bad of [{...x,id:'A'},{...x,quote:'fabricated'},{...x,kind:'MANDATORY'}, {...x,kind:kind==='COMPARE_SEPARATE_ALLOWANCES'?'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED':'COMPARE_SEPARATE_ALLOWANCES'}]){
   assert.throws(()=>compileContextualArtifact(r.task,proposal,n.host,draft,bad));guards++;
  }
  const tampered=structuredClone(art);tampered.context.questionDigest='changed';assert.throws(()=>renderContextualBrief(r.task,proposal,n.host,tampered));guards++;
  const extra={...draft,next:[...draft.next,{kind:'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED',id:'A'}]};assert.throws(()=>compileContextualArtifact(r.task,proposal,n.host,extra,x));guards++;
  cases.push({id,kind,caseDigest:n.caseDigest,hostReceiptDigest:digest(n.host),artifactDigest:digest(art),brief,referenceDigest:n.referenceDigest});
 }
}
assert.equal(cases.length+holds.length,100);
const result={schema:'dh-r55-catalog-context-extension-check/v1',status:'RESEARCH_EXTENSION_NATIVE_RECEIPT_RECOMPILE_NOT_QUALIFIED',sourceManifestSHA256:native.manifestSHA256,sourceNativeReplaySHA256:sha(fs.readFileSync(new URL('gemini-b004-catalog-native-replay.json',g))),planned:100,compiled:cases.length,holds,guards,priorNativeReceipts:100,newNativeCalls:0,modelCalls:0,counts:Object.fromEntries([...new Set(cases.map(x=>x.kind))].map(k=>[k,cases.filter(x=>x.kind===k).length])),limitations:'Literal witness rules derived from observed B004 train-only examples; not blind, no general semantic proof, no change to original reference or frozen v2 compiler; new typed context extension not yet integrated into production or formal matched protocol.',qualification:'NOT_QUALIFIED',admitted:0,cases};
fs.writeFileSync(new URL('contextual-brief-extension-receipt.json',import.meta.url),JSON.stringify(result,null,2)+'\n');
console.log(JSON.stringify({...result,cases:undefined}));
