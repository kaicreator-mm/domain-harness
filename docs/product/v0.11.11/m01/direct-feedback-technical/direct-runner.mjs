import assert from 'node:assert/strict';import {readFileSync} from 'node:fs';import {createHash} from 'node:crypto';
const bytes=readFileSync(new URL('./direct-policy.json',import.meta.url));assert.equal(createHash('sha256').update(bytes).digest('hex'),process.argv[2]);
const model=JSON.parse(bytes);assert.equal(model.schema,'dm1-b-exposed-duration-cap-tree/v1');
let raw='';for await(const c of process.stdin)raw+=c;const p=JSON.parse(raw),x=p.context.features;assert(x.length===3&&x.every(Number.isFinite));let t=model.tree;
for(let i=0;i<8&&!t.leaf;i++)t=x[t.feature]<=t.threshold?t.left:t.right;
assert(model.labels.includes(t.leaf));console.log(JSON.stringify(p.candidates.some(c=>c.id===t.leaf)?{kind:'choice',candidateId:t.leaf}:{kind:'abstain'}));
