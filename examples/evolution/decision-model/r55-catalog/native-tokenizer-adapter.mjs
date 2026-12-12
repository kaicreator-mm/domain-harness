import assert from 'node:assert/strict';
import {digest} from '../r52-dm2-compact/compact.mjs';
// Native template/tokenization protocol, independent of model transport. Caller must bind actual pinned backend separately.
export function createTokenizer(post,{bos,autoBos,context=4096}){
 assert(Number.isSafeInteger(bos)&&bos>=0&&typeof autoBos==='boolean'&&Number.isSafeInteger(context)&&context>0);
 return async (request,ms)=>{
  const kwargs=request.chat_template_kwargs;assert.deepEqual(kwargs,{enable_thinking:false});
  const rendered=(await post('/apply-template',{messages:request.messages,add_generation_prompt:true,chat_template_kwargs:kwargs},ms)).prompt;
  assert(typeof rendered==='string'&&rendered.length>0&&Buffer.byteLength(rendered)<=131072,'TEMPLATE');
  const bare=(await post('/tokenize',{content:rendered,add_special:false,parse_special:true},ms)).tokens;
  const auto=(await post('/tokenize',{content:rendered,add_special:true,parse_special:true},ms)).tokens;
  assert(Array.isArray(bare)&&Array.isArray(auto)&&auto.length>0&&bare.concat(auto).every(x=>Number.isSafeInteger(x)&&x>=0),'TOKEN_IDS');
  assert.deepEqual(auto,autoBos?[bos,...bare]:bare,'BOS_PARITY');assert(auto[0]===bos&&auto.filter(x=>x===bos).length===1,'BOS_COUNT');
  assert(auto.length+request.max_tokens<=context,'CONTEXT_BUDGET');
  return {count:auto.length,templateDigest:digest(rendered),tokenDigest:digest(auto)};
 };
}
