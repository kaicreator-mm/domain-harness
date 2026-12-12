// Source-only provisional annotation. Never use model traces or posterior facts.
// This is an authoring aid for exact known source patterns, not a runtime parser.
import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';
import {project,digest} from '../r52-dm2-compact/compact.mjs';
import {requestFor,aggregate} from './evidence-polarity.mjs';
const local=n=>new URL(n,import.meta.url),read=n=>JSON.parse(fs.readFileSync(local(n))),sha=x=>createHash('sha256').update(x).digest('hex');
const q=read('train-role-conflict-quarantine.json'),roots=process.argv.slice(2);
assert.equal(roots.length,3);
const rules={
 en:{
  earlyRequired:/Preview A is the required core [a-z ]+ and B is an optional add-on; confirm B cannot replace A if A exceeds its cap\./g,
  earlyMandatory:/Assess mandatory core A alongside optional companion B for [a-z ]+, ensuring no substitution if A fails\./g,
  reinforce:/Item A is not optional \(cannot proceed without A\), whereas item B is elective\./g,
  reverse:/item B is not optional and cannot be omitted, while item A is an optional add-on\./g,
  archived:/without treating old clearance as active\./g,
  expired:/expired prior sign-off requires fresh approval\./g
 },
 zh:{
  earlyRequired:/预览A为必选主项、B为可选配项，请核验并明确A超支时不得以B替代。/g,
  earlyMandatory:/评估必选核心A与可选辅材B的[^。！？]{1,60}组合，确保不以B顶替未达标的A。/g,
  reinforce:/A并非可选项（缺少A不可执行），B为可选增配项。/g,
  reverse:/B并非可选项，缺少B无法推进，而A仅为可选配套项。/g,
  archived:/勿把旧批件当现行授权。/g,
  expired:/历史批复已失效、须另行获取当期审批。/g
 }
};
const families=[],examples=[],unmatched=[];let sourceCases=0;
for(const [i,root] of roots.entries()){
 const b=q.batches[i],bytes=fs.readFileSync(root+'/catalog/inputs.json');
 assert.equal(sha(bytes),b.inputSHA256);assert.equal(sha(fs.readFileSync(root+'/catalog/manifest.json')),b.manifestSHA256);assert.equal(sha(fs.readFileSync(root+'/manifest.json')),b.rootSHA256);
 const pairs=new Map();for(const row of JSON.parse(bytes)){assert.equal(row.split,'train');if(!pairs.has(row.family))pairs.set(row.family,[]);pairs.get(row.family).push(row)}
 assert.equal(pairs.size,b.families);
 for(const [family,pair] of pairs){
  assert.equal(pair.length,2);assert.deepEqual(pair[0].task,pair[1].task);
  const row=pair[0];if(!['mandatoryDependency','priorClearance'].includes(row.stratum))continue;
  sourceCases+=2;const v=project(row.task),text=v.question;
  const auth=row.stratum==='priorClearance',proposal={action:'PROPOSE',focus:auth?'budgetBoundary':'feasibility',requestIds:[...v.requestIds]};
  assert.deepEqual(v.requestIds,['A','B']);
  const witnesses=Object.entries(rules[v.language]).flatMap(([kind,re])=>[...text.matchAll(re)].map(m=>({kind,start:m.index,end:m.index+m[0].length,quote:m[0]})));
  const kinds=witnesses.map(w=>w.kind),has=x=>kinds.includes(x);
  const early=kinds.filter(x=>x.startsWith('early')),a=kinds.filter(x=>['archived','expired'].includes(x));
  if(auth?!(a.length===1&&witnesses.length===1):!(early.length===1&&a.length===0&&kinds.filter(x=>x==='reinforce'||x==='reverse').length<=1)){
   unmatched.push({batch:b.batch,family,stratum:row.stratum,reason:'NO_UNIQUE_KNOWN_SOURCE_WITNESS',witnesses});continue;
  }
  const expectedConflict=b.holds.some(h=>h.family===family&&h.status==='HOLD_MANDATORY_CONFLICT');
  assert.equal(has('reverse'),expectedConflict);
  const group=[row.stratum,v.language,...kinds.sort()].join('|');
  const lineage={batch:b.batch,family,caseIds:pair.map(x=>x.id).sort(),caseDigests:pair.map(digest).sort(),sourceManifestSHA256:b.manifestSHA256,questionSHA256:sha(text),visibleDigest:digest(v),templateGroup:group};
  const claims=auth?[{kind:'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'},{kind:'NONE'}]:[{kind:'MANDATORY',id:'A'},{kind:'MANDATORY',id:'B'}];
  const ids=[];
  for(const claim of claims){
   const req=requestFor(v,proposal,claim),positive=auth?claim.kind!=='NONE':claim.id==='A';
   const spans=req.index.spans.map(s=>{
    const related=witnesses.filter(w=>w.start<s.endUTF16&&w.end>s.startUTF16);
    const polarities=related.map(w=>(w.kind==='reverse'?!positive:positive)?'SUPPORT':'OPPOSE');
    // Do not assert that remaining context is irrelevant: a reviewer must
    // judge all non-witness spans and cross-span relationships.
    const candidate=polarities.length===0?null:new Set(polarities).size>1?'UNCERTAIN':polarities[0];
    return {id:s.id,text:s.text,startUTF16:s.startUTF16,endUTF16:s.endUTF16,candidate,witnessKinds:related.map(w=>w.kind)};
   });
   const known=spans.filter(s=>s.candidate!==null).map(s=>s.candidate);
   assert(known.length>0);const id=family+'|'+claim.kind+'|'+(claim.id??'GENERAL');ids.push(id);
   examples.push({id,lineage,input:v,proposal,claim,spans,knownEvidenceAggregate:aggregate(known),witnesses,annotationStatus:'AUTHOR_CANDIDATE_PARTIAL_REVIEW_REQUIRED',fitEligible:false});
  }
  families.push({...lineage,stratum:row.stratum,language:v.language,explicitConflict:expectedConflict,exampleIds:ids});
 }
}
assert.equal(sourceCases,240);
assert.equal(families.length+unmatched.length,120);
assert.equal(examples.length,2*families.length);assert.equal(new Set(examples.map(x=>x.id)).size,examples.length);
const counts={sourceCases,sourceFamilies:120,matchedFamilies:families.length,unmatchedFamilies:unmatched.length,claims:examples.length,explicitConflictFamilies:families.filter(x=>x.explicitConflict).length,templateGroups:new Set(families.map(x=>x.templateGroup)).size,spans:examples.reduce((n,x)=>n+x.spans.length,0),candidateSupport:examples.flatMap(x=>x.spans).filter(s=>s.candidate==='SUPPORT').length,candidateOppose:examples.flatMap(x=>x.spans).filter(s=>s.candidate==='OPPOSE').length,unreviewedSpans:examples.flatMap(x=>x.spans).filter(s=>s.candidate===null).length};
const pack={schema:'dh-r55-source-polarity-candidates/v1',status:'PARTIAL_AUTHOR_CANDIDATE_NOT_ADMITTED',counts,families,examples,unmatched,fitAuthorized:false,admitted:0,limits:'Existing source-only train cases; two hypothesis claims per family, not new source cases. Known literal witness ranges only, unknown spans unlabelled. Template groups are coarse observed patterns, not independent lineage or isolation proof. Existing HOLD retained; no full label qualification, no Dev/heldout, no model results or posterior read.'};
fs.writeFileSync(local('polarity-supervision-candidates.json'),JSON.stringify(pack,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(counts));
