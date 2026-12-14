// Existing train-only source inventory; candidate extraction, not semantic seal.
import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {project,digest} from '../r52-dm2-compact/compact.mjs';
import {requestFor} from './evidence-polarity.mjs';
const local=n=>new URL(n,import.meta.url),read=n=>JSON.parse(fs.readFileSync(local(n))),sha=x=>createHash('sha256').update(x).digest('hex');
const q=read('train-role-conflict-quarantine.json'),roots=process.argv.slice(2);
assert.equal(roots.length,4);
const sourceReview=read('polarity-supervision-candidates.json'),previous=new Set(sourceReview.families.map(x=>x.family));
const explicitNone={en:'Treat this as an ordinary standalone budget check — do not assume any mandatory dependency, reimbursement, or ledger transfer.',zh:'本项为普通独立预算核查，不要假设存在必需依赖、报销条件或跨账本调拨。'};
const ordinary=['remaining','increment','feasibility','budgetBoundary'],bOnly=/(?:B is the required core|mandatory core B|item B is not optional|B为必选主项|必选核心B|B并非可选项)/iu,aOnly=/(?:A is the required core|mandatory core A|Item A is not optional|A为必选主项|必选核心A|A并非可选项)/iu;
const specificAuth=/(?:item [AB].{0,40}(?:fresh approval|current authorization)|(?:预览|条目|请求)[AB].{0,12}(?:当期审批|现行授权))/iu;
const batches=[],pool=[],roles=[],clarify=[];
for(const [i,root] of roots.entries()){
 const batch=i+3,p=root+'/catalog/',manifest=JSON.parse(fs.readFileSync(p+'manifest.json')),raw=fs.readFileSync(p+'inputs.json'),manifestSHA256=sha(fs.readFileSync(p+'manifest.json')),rootSHA256=sha(fs.readFileSync(root+'/manifest.json'));
 assert.equal(sha(raw),manifest.files['inputs.json'].sha256);assert.equal(raw.length,manifest.files['inputs.json'].bytes);
 if(i){const b=q.batches[i-1];assert.equal(b.rootSHA256,rootSHA256);assert.equal(b.manifestSHA256,manifestSHA256);assert.equal(b.inputSHA256,sha(raw))}
 const pairs=new Map();for(const row of JSON.parse(raw)){assert.equal(row.split,'train');if(!pairs.has(row.family))pairs.set(row.family,[]);pairs.get(row.family).push(row)}
 const stats={batch,rootSHA256,manifestSHA256,inputSHA256:sha(raw),families:pairs.size,cases:2*pairs.size,mandatoryFamilies:0,bOnlyLexicalCandidates:0,bothRolePatterns:0,ordinaryExclusionCandidates:0,clarifyFamilies:0,specificAuthLexicalCandidates:0};
 for(const [family,pair] of pairs){
  assert.equal(pair.length,2);assert.deepEqual(pair[0].task,pair[1].task);
  const row=pair[0],v=project(row.task),s=row.stratum,question=v.question,lineage={batch,family,caseIds:pair.map(x=>x.id).sort(),caseDigests:pair.map(digest).sort(),sourceManifestSHA256:manifestSHA256,questionSHA256:sha(question),visibleDigest:digest(v)};
  if(s==='mandatoryDependency'){
   stats.mandatoryFamilies++;const a=aOnly.test(question),b=bOnly.test(question);
   if(b&&!a)stats.bOnlyLexicalCandidates++;
   if(a&&b)stats.bothRolePatterns++;
   roles.push({...lineage,language:v.language,aPattern:a,bPattern:b,question});
  }
  if(s==='priorClearance'&&specificAuth.test(question))stats.specificAuthLexicalCandidates++;
  if(s==='clarifyCriterion'){stats.clarifyFamilies++;clarify.push({...lineage,language:v.language,question,scope:'CRITERION_AMBIGUITY_CANDIDATE_NOT_POLARITY_TARGET'})}
  if(!ordinary.includes(s)||!question.includes(explicitNone[v.language]))continue;
  stats.ordinaryExclusionCandidates++;
  const proposal={action:'PROPOSE',focus:s,requestIds:[...v.requestIds]},claim={kind:'NONE'},req=requestFor(v,proposal,claim);
  const start=question.indexOf(explicitNone[v.language]),end=start+explicitNone[v.language].length;
  const spans=req.index.spans.filter(x=>x.startUTF16<end&&x.endUTF16>start);
  assert.equal(spans.length,1);assert(!previous.has(family));
  pool.push({...lineage,stratum:s,language:v.language,input:v,proposal,claim,spans:req.index.spans.map(x=>({id:x.id,text:x.text,startUTF16:x.startUTF16,endUTF16:x.endUTF16,provisional:x.id===spans[0].id?'SUPPORT':null})),explicitExclusion:{start,end,quote:explicitNone[v.language]},templateGroup:'ORDINARY_EXCLUSION|'+s+'|'+v.language,status:'AUTHOR_CANDIDATE_REVIEW_REQUIRED',fitEligible:false});
 }
 batches.push(stats);
}
// Small balanced annotation increment from the existing inventory. No random
// split or claim of isolation; keep all members of a coarse group together.
const selected=[];
for(const s of ordinary)for(const lang of ['en','zh']){
 const items=pool.filter(x=>x.stratum===s&&x.language===lang).sort((a,b)=>sha('R55-POLARITY-COMPLEMENT:'+a.family).localeCompare(sha('R55-POLARITY-COMPLEMENT:'+b.family)));
 assert(items.length>=3);selected.push(...items.slice(0,3));
}
assert.equal(selected.length,24);assert.equal(new Set(selected.map(x=>x.family)).size,24);
const sums=Object.fromEntries(['families','cases','mandatoryFamilies','bOnlyLexicalCandidates','bothRolePatterns','ordinaryExclusionCandidates','clarifyFamilies','specificAuthLexicalCandidates'].map(k=>[k,batches.reduce((n,x)=>n+x[k],0)]));
const out={schema:'dh-r55-polarity-complementary-inventory/v1',status:'PARTIAL_SOURCE_INVENTORY_NO_FIT_SPLIT',batches,counts:sums,selectedNoneFamilies:selected.length,selectedSourceCases:selected.length*2,selected,roles,clarify,fitAuthorized:false,admitted:0,limits:'Four available exact train-only batches, not complete source inventory. Lexical screen can miss paraphrases, no absence proof. Explicit ordinary exclusion is a candidate only, other spans unlabelled; no claim of independent template split. Criterion ambiguity is not automatically evidence-polarity UNCERTAIN. Specific-auth pattern counts are risk signals, not semantic labels. Existing role/authorization holds unchanged; no model outputs or evaluation labels used.'};
fs.writeFileSync(local('polarity-complementary-inventory.json'),JSON.stringify(out,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({counts:sums,batches,selectedNoneFamilies:24}));
