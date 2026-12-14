import assert from 'node:assert/strict';
import fs from 'node:fs';import {mkdtempSync,rmSync} from 'node:fs';import {tmpdir} from 'node:os';import {join} from 'node:path';
import {openTechnicalLedger} from './cumulative-technical-ledger.mjs';import {createTokenizer} from './native-tokenizer-adapter.mjs';
const root=mkdtempSync(join(tmpdir(),'dh-r55-ledger-')),file=join(root,'ledger.jsonl'),purpose='LOCAL_SYNTHETIC_TRANSPORT_TEST',caps={caseExposures:2,tokenizations:4,transportCalls:4,promptTokens:400,completionTokens:1024,nativeCalls:4};let guards=0,checks=0;
const reject=f=>{assert.throws(f);guards++};
try{
 let l=openTechnicalLedger(file,caps,purpose);l.reserve('D1/one',{caseExposures:1});l.reserve('D1/one/pre',{tokenizations:1});l.reserve('D1/one/transport',{transportCalls:1,promptTokens:100,completionTokens:256});const before=l.snapshot();checks++;
 reject(()=>openTechnicalLedger(file,caps,purpose));reject(()=>l.reserve('D1/one/transport',{transportCalls:1}));reject(()=>l.reserve('over',{promptTokens:301}));reject(()=>l.reserve('negative',{nativeCalls:-1}));reject(()=>l.reserve('unknown',{gpuSeconds:1}));assert.deepEqual(l.snapshot(),before);l.close();
 l=openTechnicalLedger(file,caps,purpose);assert.deepEqual(l.snapshot(),before);checks++;l.reserve('D2/two',{caseExposures:1});reject(()=>l.reserve('D2/three',{caseExposures:1}));l.close();
 reject(()=>openTechnicalLedger(file,{...caps,promptTokens:401},purpose));reject(()=>openTechnicalLedger(file,caps,'LIVE_MODEL'));const original=fs.readFileSync(file,'utf8');fs.appendFileSync(file,'{');reject(()=>openTechnicalLedger(file,caps,purpose));fs.writeFileSync(file,original.replace('"promptTokens":100','"promptTokens":101'));reject(()=>openTechnicalLedger(file,caps,purpose));
 const req={messages:[{role:'user',content:'neutral technical template'}],max_tokens:256,chat_template_kwargs:{enable_thinking:false}};
 let endpoints=[];const post=async(path,body)=>{endpoints.push(path);return path==='/apply-template'?{prompt:'mock rendered'}:{tokens:[1,2,3]}};
 const tok=createTokenizer(post,{bos:1,autoBos:false});assert.equal((await tok(req,1000)).count,3);assert.deepEqual(endpoints,['/apply-template','/tokenize','/tokenize']);checks++;
 for(const bad of [[2,3],[1,1,2]]){const t=createTokenizer(async(path)=>path==='/apply-template'?{prompt:'mock'}:{tokens:bad},{bos:1,autoBos:false});await assert.rejects(()=>t(req,1000));guards++}
 const over=createTokenizer(post,{bos:1,autoBos:false,context:258});await assert.rejects(()=>over(req,1000));guards++;
 console.log(JSON.stringify({status:'TECHNICAL_LEDGER_AND_MOCK_TEMPLATE_ONLY',checks,guards,restartReservationPreserved:true,liveTokenizerVerified:false,dispatch:false},null,2))
}finally{rmSync(root,{recursive:true,force:true})}
