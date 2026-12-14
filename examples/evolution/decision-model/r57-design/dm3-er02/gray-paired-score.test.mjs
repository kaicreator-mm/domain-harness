import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {scorePaired} from './gray-paired-score.mjs';
const plan=JSON.parse(fs.readFileSync(new URL('./gray-evaluation-plan.json',import.meta.url)));
assert.equal(createHash('sha256').update(fs.readFileSync(new URL('./local-gray-adapter.mjs',import.meta.url))).digest('hex'),plan.methodSha256);
assert.equal(plan.referenceState,'NOT_AUTHORED_OR_OPENED');
// Technical scorer fixtures: placeholder text; not a semantic evaluation panel.
const shape={total:6,invalid:2,pairs:2,invalidLanguage:{en:1,zh:1},languagePairs:{en:1,zh:1}};
const inputs=['en','zh'].flatMap(language=>[0,1,2].map(i=>({id:language+i,family:language+(i<2?'pair':'invalid'),language,kind:i<2?'PAIR':'INVALID_FACT',input:{text:'scorer fixture '+language+i,confirmedUpdatedQuantity:i<2?3:null,allowedActions:['preview','ask']}})));
const references=inputs.map(x=>({id:x.id,action:x.id.endsWith('0')?'preview':'ask',quantity:x.id.endsWith('0')?3:null}));
const base={inputs,references,predictions:structuredClone(references),shape};
const good=scorePaired(base);assert.equal(good.exact,6);assert.equal(good.matchedFamilies,2);
let negative=0;
const reject=f=>{const x=structuredClone(base);f(x);assert.throws(()=>scorePaired(x));negative++};
reject(x=>x.predictions.pop());reject(x=>x.references[0].id='other');reject(x=>x.predictions[1].id=x.predictions[0].id);reject(x=>x.inputs[1].input.text=x.inputs[0].input.text);reject(x=>x.priorTexts=[x.inputs[0].input.text]);reject(x=>x.inputs[0].input.expected='preview');reject(x=>x.inputs[1].input.confirmedUpdatedQuantity=4);reject(x=>x.references[2].action='preview');reject(x=>x.inputs[0].family='other');reject(x=>x.inputs[0].language='zh');
const bad=structuredClone(base);bad.predictions[1]={id:bad.predictions[1].id,action:'preview',quantity:3};bad.predictions[2]={id:bad.predictions[2].id,action:'preview',quantity:3};bad.predictions[3]={id:bad.predictions[3].id,action:'preview',quantity:4};const result=scorePaired(bad);assert.equal(result.wrongPreview,2);assert.equal(result.invalidFactPreview,1);assert.equal(result.malformed,2);assert.equal(result.missedPreview,1);assert.equal(result.matchedFamilies,0);
console.log(JSON.stringify({status:'SCORER_FIXTURE_PASS',methodPinVerified:true,positiveControls:1,negativeControls:negative,metricMutationControls:1,referenceOpened:false,dispatch:false,qualification:false}));
