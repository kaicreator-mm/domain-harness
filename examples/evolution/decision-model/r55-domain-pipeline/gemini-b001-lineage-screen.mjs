import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {join} from 'node:path';import {digest} from './pipeline.mjs';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex');
const root=process.argv[2],intake=read(new URL('gemini-b001-actual-intake-receipt.json',import.meta.url));
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),intake.delivery.manifestSHA256);
const defs=[['air-quality','air',false],['water-hardness','water',true],['workshop-planning','workshop',true],['inventory-fulfillment','inventory',true],['commercial-order','order',true],['transport-logistics','transport',true],['education-learning','education',true],['customer-support','support',true],['energy-monitoring','energy',true],['document-compliance','compliance',true]];
const summaries=[];
const qnorm=(q,mask=false)=>{let v=q.normalize('NFKC').toLowerCase();if(mask)v=v.replace(/\p{N}+/gu,'#');return v.replace(/[^\p{L}\p{N}#]+/gu,'')};
const add=(m,k,v)=>{if(!m.has(k))m.set(k,[]);m.get(k).push(v)};
for(const [domain,key,hasWorld] of defs){
 const i=intake.domains.find(x=>x.domain===domain);assert.equal(i.status,'QUARANTINE_PENDING_NATIVE_AND_SEMANTIC_REVIEW');
 const p=join(root,domain),mb=fs.readFileSync(join(p,'manifest.json'));assert.equal(sha(mb),i.manifestSHA256);const m=JSON.parse(mb);
 for(const n of ['inputs.json','references.json',...(hasWorld?['host-worlds.json']:[])]){const b=fs.readFileSync(join(p,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
 const ext=read(join(p,'inputs.json')),refs=read(join(p,'references.json')),ew=hasWorld?read(join(p,'host-worlds.json')):{};
 assert.equal(ext.length,500);assert.deepEqual(ext.map(x=>x.id).sort(),i.candidateIds);
 const old=(n)=>['pilot-01-','pilot-02-','pilot-03-'].map(b=>read(new URL('../r55-'+key+'/'+b+n,import.meta.url)));
 const prior=old('inputs.json').flat(),pw=hasWorld?Object.assign({},...old('host-worlds.json')):{};
 assert.equal(prior.length,450);assert.deepEqual(Object.fromEntries(['train','cal','dev'].map(s=>[s,prior.filter(x=>x.split===s).length])),{train:300,cal:50,dev:100});
 assert(ext.every(x=>x.split==='train'));assert.equal(new Set([...ext,...prior].map(x=>x.id)).size,950);
 const pairMap=new Map(),requestWorldMap=new Map(),questionMap=new Map(),maskedMap=new Map(),requestMap=new Map(),familyMap=new Map();
 for(const [source,rows,world] of [['external',ext,ew],['prior',prior,pw]]){
  for(const r of rows){
   const e={id:r.id,family:r.family,source,split:r.split,language:r.language,stratum:r.stratum};
   const request=digest([r.hostScope,r.task.request]),fingerprint=digest([r.hostScope,r.task.request,world[r.id]??null]);
   add(requestMap,request,e);add(requestWorldMap,fingerprint,e);add(questionMap,qnorm(r.task.question),e);add(maskedMap,qnorm(r.task.question,true),e);add(familyMap,r.family,{...e,fingerprint});
  }
 }
 for(const [family,rows] of familyMap){assert.equal(rows.length,2);const r=rows[0];add(pairMap,digest(rows.map(x=>x.fingerprint).sort()),{family,source:r.source,split:r.split,language:r.language,stratum:r.stratum})}
 const groups=(map,mode)=>[...map.values()].filter(g=>g.some(r=>r.source==='external')&&new Set(g.map(r=>r.family)).size>1&&(mode==='crossSplit'?g.some(r=>r.source==='prior'&&r.split!=='train'):mode==='priorTrain'?g.some(r=>r.source==='prior'&&r.split==='train'):g.filter(r=>r.source==='external').length>1&&new Set(g.filter(r=>r.source==='external').map(r=>r.family)).size>1));
 const indexes={exactPair:pairMap,exactRequestWorld:requestWorldMap,exactRequest:requestMap,normalizedQuestion:questionMap,digitMaskedQuestion:maskedMap};
 const risks={},families=new Set();
 for(const [kind,map] of Object.entries(indexes)){risks[kind]={};for(const mode of ['crossSplit','priorTrain','withinExternal']){const g=groups(map,mode);const affected=[...new Set(g.flatMap(x=>x.filter(r=>r.source==='external').map(r=>r.family)))].sort();risks[kind][mode]={groups:g.length,externalFamilies:affected.length,affectedFamilies:affected};if(mode==='crossSplit'&&['exactPair','exactRequestWorld'].includes(kind))for(const f of affected)families.add(f)}}
 const clusters=Object.fromEntries([...new Set(refs.map(r=>r.mechanismCluster??r.mechanism??'UNDECLARED'))].map(k=>[k,new Set(refs.filter(r=>(r.mechanismCluster??r.mechanism??'UNDECLARED')===k).map(r=>r.family)).size]));
 summaries.push({domain,externalCases:500,externalFamilies:250,priorCases:450,risks,exactCrossSplitReviewPriority:[...families].sort(),declaredClusterFamilies:clusters,disposition:'ALL_EXTERNAL_REMAIN_QUARANTINED'});
 console.log(JSON.stringify({domain,exactPairCross:risks.exactPair.crossSplit.groups,exactRequestWorldCross:risks.exactRequestWorld.crossSplit.groups,requestCross:risks.exactRequest.crossSplit.groups,exactPairInternal:risks.exactPair.withinExternal.groups,exactPairPriorTrain:risks.exactPair.priorTrain.groups,reviewPriority:families.size}));
}
const result={schema:'dh-r55-gemini-b001-lineage-screen/v1',status:'RISK_SCREEN_NOT_SEMANTIC_SEAL',domains:summaries,externalCases:5000,priorCases:4500,reviewPriorityFamilies:summaries.reduce((n,d)=>n+d.exactCrossSplitReviewPriority.length,0),limits:'Exact keys do not certify semantic independence; matched request/world can have different business goals. Digit-masked questions only coarse risk; not entity or semantic normalization. No reference/heldout independent data access. No release, scoring, training or dispatch.',admitted:0,dispatch:false,heldout:'NOT_READ'};
fs.writeFileSync(new URL('gemini-b001-lineage-screen.json',import.meta.url),JSON.stringify(result,null,2)+'\n');
