import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {join} from 'node:path';
import {project,bind,digest} from '../r52-dm2-compact/compact.mjs';
const read=p=>JSON.parse(fs.readFileSync(p)),sha=b=>createHash('sha256').update(b).digest('hex'),here=new URL('.',import.meta.url),g=new URL('../r55-domain-pipeline/',here),root=process.argv[2],p=join(root,'catalog'),intake=read(join(root,'intake-receipt.json')),m=read(join(p,'manifest.json')),npath=new URL('gemini-b005-catalog-native-replay.json',g),native=read(npath);
assert.equal(intake.root.sha256,sha(fs.readFileSync(join(root,'manifest.json'))));assert.equal(intake.structuralCases,6000);assert.equal(sha(fs.readFileSync(join(p,'manifest.json'))),native.manifestSHA256);assert.equal(native.counts.MATCH_NATIVE_FACTS_AND_ARITHMETIC,500);
for(const n of ['inputs.json','references.json','decision-supervision.json','family-index.json']){const b=fs.readFileSync(join(p,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const rows=read(join(p,'inputs.json')),refs=new Map(read(join(p,'references.json')).map(x=>[x.id,x])),labels=new Map(read(join(p,'decision-supervision.json')).map(x=>[x.id,x])),hosts=new Map(native.outcomes.map(x=>[x.id,x]));
// Only prior cal/dev INPUTS are consumed locally for collision screening; never exported.
const files=['pilot-01-inputs.json','pilot-02-cal-inputs.json','pilot-02-dev-inputs.json','pilot-03-train-inputs.json','pilot-04-inputs.json'];
const prior=files.flatMap(n=>read(new URL(n,here))).filter(x=>['cal','dev'].includes(x.split));assert.equal(prior.length,150);
const request=t=>digest(t.requests),norm=q=>q.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,''),masked=q=>norm(q.replace(/\p{N}+/gu,'#'));
const oldRequests=new Set(prior.map(x=>request(x.task))),oldQuestions=new Set(prior.map(x=>norm(x.task.question))),oldMasked=new Set(prior.map(x=>masked(x.task.question)));
const groups=new Map();for(const x of rows){assert.equal(x.split,'train');if(!groups.has(x.family))groups.set(x.family,[]);groups.get(x.family).push(x)}
const candidates=[],held=[];
for(const [family,rs] of groups){
 assert.equal(rs.length,2);assert.equal(digest(rs[0].task),digest(rs[1].task));assert.equal(new Set(rs.map(x=>x.hostWorld)).size,2);
 const x=rs[0],r=refs.get(x.id),l=labels.get(x.id),proposal=r.expectedProposal;const reason=[];
 for(const y of rs){const a=refs.get(y.id),v=labels.get(y.id),h=hosts.get(y.id);assert.equal(h.caseDigest,digest(y));assert.equal(h.referenceDigest,digest(a));assert.equal(h.comparison,'MATCH_NATIVE_FACTS_AND_ARITHMETIC');assert.deepEqual(a.expectedProposal,proposal);assert.deepEqual({action:v.action,focus:v.focus,requestIds:v.requestIds},proposal);assert.deepEqual(v.roleBindings,l.roleBindings);assert.equal(v.contextObligation,l.contextObligation);bind(y.task,proposal)}
 if(oldRequests.has(request(x.task)))reason.push('EXACT_CROSS_SPLIT_TYPED_REQUEST');
 if(oldQuestions.has(norm(x.task.question))||oldMasked.has(masked(x.task.question)))reason.push('CROSS_SPLIT_NORMALIZED_QUESTION');
 if(reason.length){held.push({family,reason});continue}
 candidates.push({family,language:x.language,stratum:x.stratum,visible:project(x.task),proposal,reviewContext:{obligation:l.contextObligation,roles:l.roleBindings,evidence:l.visibleEvidenceBasis},cases:rs.map(y=>({id:y.id,caseDigest:digest(y),referenceDigest:digest(refs.get(y.id)),nativeReceiptDigest:digest(hosts.get(y.id))})),rank:sha(Buffer.from('R55-B005-VISIBLE-50:'+family))});
}
const strata=[...new Set(candidates.map(x=>x.stratum))].sort();assert.equal(strata.length,10);
const selected=[];
for(const [i,s] of strata.entries())for(const lang of ['en','zh']){
 const take=lang===(i%2===0?'en':'zh')?3:2,available=candidates.filter(x=>x.stratum===s&&x.language===lang).sort((a,b)=>a.rank.localeCompare(b.rank));assert(available.length>=take,'INSUFFICIENT_STRATUM:'+s+':'+lang);selected.push(...available.slice(0,take))
}
assert.equal(selected.length,50);assert.equal(selected.filter(x=>x.language==='en').length,25);assert.equal(new Set(selected.map(x=>digest(x.visible))).size,50);
const review={schema:'dh-r55-catalog-visible-review-panel/v1',status:'CANDIDATE_ONLY_INDEPENDENT_SEMANTIC_AUDIT_REQUIRED',sourceManifestSHA256:native.manifestSHA256,sourceNativeReplaySHA256:sha(fs.readFileSync(npath)),sourceRootSHA256:intake.root.sha256,selection:'50 families: five per stratum, alternating 3/2 EN/ZH by sorted stratum; SHA256 rank of literal R55-B005-VISIBLE-50:family; exclude exact prior cal/dev request and normalized/masked question collisions. No model scores used. Candidate audit not an independent evaluation.',priorCalDevInputFileSHA256:Object.fromEntries(files.map(n=>[n,sha(fs.readFileSync(new URL(n,here)))])),priorCalDevCases:150,sourceFamilies:250,screenedFamilies:candidates.length,held,reviewFamilies:50,reviewCases:100,visibleTrainingExamplesIfQualified:50,selectionOnly:true,contextLabelsNotFitAuthorized:true,fitAuthorized:false,admitted:0,semanticCertified:false,heldout:'NOT_READ',selected};
fs.writeFileSync(new URL('train-visible-review-panel.json',here),JSON.stringify(review,null,2)+'\n');
console.log(JSON.stringify({...review,selected:undefined,held:held.length}));
