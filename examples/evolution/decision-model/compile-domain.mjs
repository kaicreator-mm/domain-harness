import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
const sha=b=>createHash('sha256').update(b).digest('hex');
export function compileDomain(profile,rows,refs,sha) {
 const fail=(ok,code)=>{if(!ok)throw Error(code)};
 const str=x=>typeof x==='string'&&x.length>0;
 const unique=x=>Array.isArray(x)&&x.length>0&&x.every(str)&&new Set(x).size===x.length;
 fail(profile.schema==='dh-domain-decision-training/v1'&&str(profile.id)&&str(profile.projectionRevision)&&str(profile.abstainDefinition)&&unique(profile.languages),'PROFILE');
 fail(Array.isArray(profile.contracts)&&unique(profile.contracts.map(c=>c.id)),'CONTRACTS');
 const cs=new Map(profile.contracts.map(c=>[c.id,c]));
 for(const c of cs.values())fail(unique(c.contextKeys)&&Array.isArray(c.requiredContextKeys)&&c.requiredContextKeys.every(k=>c.contextKeys.includes(k))&&unique(c.candidateIds)&&c.candidateIds.length>=2&&!c.candidateIds.includes('abstain')&&[undefined,'fixed','eligible-subset'].includes(c.candidateMode)&&str(c.nativeBoundary),'CONTRACT');
 const blocked=new Set(['label','expected','target','outcome','terminal','feedback','originalChoice','domainValidation','evidenceDigest','correct','modelOutput']);
 const noLeak=v=>{if(v&&typeof v==='object')for(const [k,x] of Object.entries(v)){fail(!blocked.has(k),'POST_OUTCOME_INPUT');noLeak(x)}};
 const canon=v=>Array.isArray(v)?v.map(canon):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canon(v[k])])):v;
 const refMap=new Map();
 for(const ref of refs){fail(str(ref.id)&&!refMap.has(ref.id),'DUPLICATE_REFERENCE');refMap.set(ref.id,ref)}
 const seen=new Set(),semantic=new Set(),output=[],counts={};
 for(const row of rows){
  fail(row.split==='train'&&str(row.id)&&str(row.family)&&str(row.sourceGroup)&&str(row.sourceKind)&&profile.languages.includes(row.language)&&!seen.has(row.id),'TRAIN_PARTITION_OR_IDENTITY');
  seen.add(row.id);
  const p=row.input,c=cs.get(p?.decisionId);
  fail(c&&Object.keys(p).sort().join(',')==='candidates,context,decisionId,goal'&&str(p.goal)&&p.context&&typeof p.context==='object'&&!Array.isArray(p.context),'INPUT_CONTRACT');
  fail(Object.keys(p.context).every(k=>c.contextKeys.includes(k))&&c.requiredContextKeys.every(k=>Object.hasOwn(p.context,k)),'CONTEXT_CONTRACT');
  noLeak(p);
  fail(Array.isArray(p.candidates)&&p.candidates.every(x=>Object.keys(x).sort().join(',')==='definition,id'&&str(x.definition)&&c.candidateIds.includes(x.id))&&p.candidates.length>=2&&new Set(p.candidates.map(x=>x.id)).size===p.candidates.length&&(c.candidateMode==='eligible-subset'||p.candidates.length===c.candidateIds.length),'CANDIDATES');
  const key=JSON.stringify(canon({...p,candidates:[...p.candidates].sort((a,b)=>a.id.localeCompare(b.id,'en'))}));
  fail(!semantic.has(key),'DUPLICATE_SEMANTIC_STATE');semantic.add(key);
  const ref=refMap.get(row.id);
  fail(ref&&ref.status==='ACCEPTED'&&str(ref.referenceId)&&str(ref.reason)&&ref.inputSha256===sha(JSON.stringify(p)),'REFERENCE_REQUIRED');
  const choices=Object.fromEntries(p.candidates.map(x=>[x.id,x.definition]));choices.abstain=profile.abstainDefinition;
  fail(Object.hasOwn(choices,ref.target),'TARGET_NOT_ELIGIBLE');
  output.push({id:row.id,family:row.family,sourceGroup:row.sourceGroup,state:JSON.stringify({decisionId:p.decisionId,goal:p.goal,context:p.context}),questions:{choice:{type:'choice',instructions:p.goal,criteria:choices}},expected:{choice:ref.target}});
  const g=counts[c.id]??={rows:0,labels:{}};g.rows++;g.labels[ref.target]=(g.labels[ref.target]??0)+1;
 }
 fail(output.length>0&&seen.size===refMap.size&&cs.size===Object.keys(counts).length,'INCOMPLETE_TRAIN_SCOPE');
 return {rows:output,counts};
}

export function prepareDomainRun(profileBytes,inputBytes,referenceBytes){
 const p=JSON.parse(profileBytes),s=p.referenceSeal;
 if(!s||sha(inputBytes)!==s.trainInputsSha256||sha(referenceBytes)!==s.trainReferencesSha256)throw Error('SEALED_TRAIN_BYTES');
 const {rows,counts}=compileDomain(p,JSON.parse(inputBytes),JSON.parse(referenceBytes),sha);
 const train=rows.map(x=>JSON.stringify(x)).join('\n')+'\n';
 const plan={schema:'dh-domain-train-plan/v1',profileId:p.id,profileSha256:sha(profileBytes),projectionRevision:p.projectionRevision,contracts:p.contracts.map(x=>x.id),referenceSeal:s,backend:p.backend,trainSha256:sha(train),trainRows:rows.length,families:new Set(rows.map(r=>r.family)).size,counts,status:'PREPARED_NOT_TRAINED'};
 return {train,plan};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [profile,input,refs,out]=process.argv.slice(2);
 if(!profile||!input||!refs||!out)throw Error('usage: node compile-domain.mjs profile.json train-inputs.json train-references.json new-output-dir');
 const result=prepareDomainRun(readFileSync(profile),readFileSync(input),readFileSync(refs));
 mkdirSync(out,{recursive:false});
 writeFileSync(join(out,'train.jsonl'),result.train,{flag:'wx'});
 writeFileSync(join(out,'plan.json'),JSON.stringify(result.plan,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify(result.plan));
}
