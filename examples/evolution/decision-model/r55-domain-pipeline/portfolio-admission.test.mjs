import assert from 'node:assert/strict';
import {inspectPortfolio,requirePortfolioCandidate} from './portfolio-admission.mjs';
const r=inspectPortfolio();assert.equal(r.raw,5400);assert.equal(r.held,356);assert.equal(r.candidates,5044);assert.equal(r.results.length,12);
let denied=0;for(const p of ['SEAL','SCORE','FIT','DISPATCH','PUBLISH','TRAIN']){assert.throws(()=>inspectPortfolio(p));denied++}
for(const d of r.results){assert.equal(d.candidateIds.length,d.candidates);assert.equal(d.heldIds.length,d.held);const a=new Set(d.candidateIds);assert(d.heldIds.every(id=>!a.has(id)));assert.equal(d.candidates+d.held,d.raw)}
// Inspect the full deny set in one actual pass rather than 356 expensive corpus reloads.
for(const d of r.results.filter(x=>x.held)){assert.throws(()=>requirePortfolioCandidate(d.domain,d.heldIds[0]));denied++}
assert.throws(()=>requirePortfolioCandidate('catalog','not-found'));denied++;
assert.equal(requirePortfolioCandidate('catalog',r.results[0].candidateIds[0]).authority,'NONE');
console.log(JSON.stringify({schema:'dh-r55-portfolio-candidate-admission-technical/v1',...r,denied,heldout:'NOT_READ',modelCalls:0},null,2));
