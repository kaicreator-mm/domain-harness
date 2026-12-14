import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {digest,project} from '../r52-dm2-compact/compact.mjs';
const here=new URL('.',import.meta.url),raw=n=>fs.readFileSync(new URL(n,here)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex'),c=read('visible-fit-candidate-compilation.json'),p=read('train-visible-review-panel.json'),rows=raw('visible-fit-candidates.jsonl').toString().trim().split('\n').map(JSON.parse);
assert.equal(sha(raw('visible-fit-candidates.jsonl')),c.datasetSHA256);assert.equal(rows.length,45);assert.equal(c.fitAuthorized,false);
const prior=[];
for(const [n,h] of Object.entries(p.priorCalDevInputFileSHA256)){assert.equal(sha(raw(n)),h);prior.push(...read(n).filter(x=>['cal','dev'].includes(x.split)))}
assert.equal(prior.length,150);
const groups=new Map();for(const r of prior){if(!groups.has(r.family))groups.set(r.family,[]);groups.get(r.family).push(r)}
assert.equal(groups.size,75);const held=[...groups.values()].map(v=>{assert.equal(v.length,2);assert.deepEqual(project(v[0].task),project(v[1].task));return {family:v[0].family,language:v[0].language,stratum:v[0].stratum,visible:project(v[0].task)}});
const norm=s=>s.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,'');
// Two deliberately separate lexical screens. Removing the authoring bracket is
// lossy and diagnostic only; do not treat score as a semantic split seal.
function core(s){const q=s.normalize('NFKC');const marker=q.match(/\[[^\]]*CAT[456]-\d+\]/iu);return marker?q.slice(marker.index+marker[0].length):q}
const shingles=s=>{const z=[...norm(s).replace(/\p{N}+/gu,'#')];return new Set(z.map((_,i)=>z.slice(i,i+3).join('')).filter(x=>[...x].length===3))};
function sim(a,b){const A=shingles(a),B=shingles(b),i=[...A].filter(x=>B.has(x)).length;return A.size+B.size-i?i/(A.size+B.size-i):0}
const comparisons=rows.map((r,i)=>{
 const f=c.lineage[i];assert.equal(digest(r),f.exampleDigest);const same=held.filter(h=>h.language===r.input.language);assert(same.length>0);
 const pairs=same.map(h=>({family:h.family,stratum:h.stratum,rawSimilarity:sim(r.input.question,h.visible.question),coreSimilarity:sim(core(r.input.question),core(h.visible.question)),exactVisible:digest(r.input)===digest(h.visible)}));
 const top=pairs.sort((a,b)=>b.coreSimilarity-a.coreSimilarity||a.family.localeCompare(b.family))[0];
 return {family:f.family,language:f.language,mechanismGroup:f.mechanismGroup,nearest:top,exactVisibleCollisions:pairs.filter(x=>x.exactVisible).length,lexicalRiskAt060:pairs.some(x=>x.coreSimilarity>=.6),samePublicStratum:pairs.filter(x=>x.stratum===f.mechanismGroup).length,disposition:'UNRESOLVED_LATENT_TEMPLATE_PROVENANCE'};
});
const summary={schema:'dh-r55-visible-train-lineage-risk/v1',status:'ACTUAL_LEXICAL_SCREEN_NOT_SEMANTIC_SEAL',datasetSHA256:c.datasetSHA256,reviewComment:c.reviewComment,candidateFamilies:45,calDevInputFamilies:75,calDevInputCases:150,sameLanguageComparisons:rows.reduce((n,x)=>n+held.filter(h=>h.language===x.input.language).length,0),exactVisibleCollisions:comparisons.reduce((n,x)=>n+x.exactVisibleCollisions,0),lexicalRiskAt060:comparisons.filter(x=>x.lexicalRiskAt060).length,sharedPublicStratum:comparisons.filter(x=>x.samePublicStratum>0).length,comparisons,limits:'Character-trigram Jaccard after NFKC/number masking, with optional removal of exact CAT batch bracket prefix; 0.60 is heuristic screening only, not a pass/fail threshold. Cross-language semantic/template reuse is not established by this comparison. No cal/dev references read, no evaluation text exported, no model dispatch or training admission.',fitAuthorized:false,admitted:0};
fs.writeFileSync(new URL('visible-train-lineage-risk.json',here),JSON.stringify(summary,null,2)+'\n');console.log(JSON.stringify({...summary,comparisons:undefined}));
