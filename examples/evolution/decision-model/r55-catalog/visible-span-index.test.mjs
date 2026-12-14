import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {indexQuestion,inspectAnnotation} from './visible-span-index.mjs';
const local=n=>new URL(n,import.meta.url),read=n=>JSON.parse(fs.readFileSync(local(n))),sha=x=>createHash('sha256').update(x).digest('hex');
let tests=0;const check=f=>{f();tests++};
const question='A costs 3.14. 甲😀；B可选。',idx=indexQuestion(question);
check(()=>assert.equal(idx.spans.length,3));
check(()=>assert.equal(idx.spans.map(s=>s.text).join(''),question));
check(()=>assert(idx.spans.every(s=>question.slice(s.startUTF16,s.endUTF16)===s.text)));
check(()=>assert(idx.spans.every(s=>[...question].slice(s.startCodePoint,s.endCodePoint).join('')===s.text)));
const a={assessment:'SUPPORTED',supportingIds:['S01'],opposingIds:[]};
check(()=>assert.equal(inspectAnnotation(question,idx,a).dispatchAllowed,false));
check(()=>assert.equal(inspectAnnotation(question,idx,a).semanticStatus,'UNVERIFIED'));
check(()=>assert.throws(()=>inspectAnnotation(question+'x',idx,a)));
check(()=>assert.throws(()=>inspectAnnotation(question,idx,{...a,supportingIds:[]})));
check(()=>assert.throws(()=>inspectAnnotation(question,idx,{...a,supportingIds:['S99']})));
check(()=>assert.throws(()=>inspectAnnotation(question,idx,{...a,supportingIds:['S01','S01']})));
check(()=>assert.throws(()=>inspectAnnotation(question,idx,{...a,opposingIds:['S01']})));
check(()=>assert.throws(()=>inspectAnnotation(question,idx,{...a,dispatchAllowed:true})));
check(()=>assert.throws(()=>inspectAnnotation(question,idx,{...a,assessment:'CONFLICT'})));
check(()=>assert.equal(inspectAnnotation(question,idx,{assessment:'CONFLICT',supportingIds:['S01'],opposingIds:['S02']}).fitAuthorized,false));
check(()=>assert.throws(()=>indexQuestion('')));
check(()=>assert.throws(()=>indexQuestion('x;'.repeat(65))));
const q=read('train-role-conflict-quarantine.json'),batches=[],annotations=[];let total=0,spanCount=0;
for(const [i,root] of process.argv.slice(2).entries()){
 const b=q.batches[i],raw=fs.readFileSync(root+'/catalog/inputs.json'),m=fs.readFileSync(root+'/catalog/manifest.json');
 assert.equal(sha(raw),b.inputSHA256);assert.equal(sha(m),b.manifestSHA256);assert.equal(sha(fs.readFileSync(root+'/manifest.json')),b.rootSHA256);
 const groups=new Map();for(const r of JSON.parse(raw)){assert.equal(r.split,'train');if(!groups.has(r.family))groups.set(r.family,[]);groups.get(r.family).push(r)}
 assert.equal(groups.size,b.families);
 const holds=new Map(b.holds.map(h=>[h.family,h])),summary={batch:b.batch,families:0,cases:0,spans:0,holdFamilies:0,existingWitnessesBound:0};
 for(const [family,pair] of groups){
  assert.equal(pair.length,2);assert.deepEqual(pair[0].task,pair[1].task);
  const question=pair[0].task.question,index=indexQuestion(question);
  assert(index.spans.every(s=>question.slice(s.startUTF16,s.endUTF16)===s.text&&[...question].slice(s.startCodePoint,s.endCodePoint).join('')===s.text));
  summary.families++;summary.cases+=2;summary.spans+=index.spans.length;
  const h=holds.get(family);if(h){
   assert.equal(index.questionSHA256,h.questionSHA256);assert.deepEqual(pair.map(r=>r.id).sort(),h.caseIds);
   const witnesses=h.evidence.map(e=>{
    assert.equal([...question].slice(e.start,e.end).join(''),e.quote);
    const ids=index.spans.filter(s=>s.startCodePoint<e.end&&s.endCodePoint>e.start).map(s=>s.id);
    assert(ids.length>0);summary.existingWitnessesBound++;return {spanIds:ids,sourceCodePointStart:e.start,sourceCodePointEnd:e.end};
   });
   summary.holdFamilies++;annotations.push({batch:b.batch,family,caseIds:h.caseIds,sourceManifestSHA256:b.manifestSHA256,index,existingWitnessRanges:witnesses,status:'PENDING_AUTHOR_ANNOTATION'});
  }
 }
 batches.push(summary);total+=summary.cases;spanCount+=summary.spans;
}
assert.equal(total,1200);assert.equal(annotations.length,92);
const result={schema:'dh-r55-visible-span-index-receipt/v1',status:'ACTUAL_TRAIN_SOURCE_INDEX_VERIFIED',tests,cases:total,families:600,spans:spanCount,holdFamilies:annotations.length,batches,semanticCertified:false,dispatchAllowed:false,fitAuthorized:false,limits:'Generic punctuation partition, not semantic parsing. Existing hold spans mapped to enclosing source segments; no label correction or authorization. No model calls.'};
fs.writeFileSync(local('visible-span-index-receipt.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});
fs.writeFileSync(local('visible-span-hold-annotation-inputs.json'),JSON.stringify({schema:'dh-r55-visible-span-hold-annotation-inputs/v1',status:'TRAIN_ONLY_SOURCE_INDEX_NO_TARGETS',families:annotations},null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify(result));
