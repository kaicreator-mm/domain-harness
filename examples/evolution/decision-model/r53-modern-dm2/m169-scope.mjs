// M169 host-supplied turn scope. The caller must obtain trusted confirmation independently of the model.
// This is a research boundary, not authentication, NL scope extraction or production identity.
import assert from 'node:assert/strict';
import {validateTask,bind,digest} from '../r52-dm2-compact/compact.mjs';
import {menu as legalMenu,project,screen} from './m168-proposal.mjs';
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
export function authorize(task,turn){
 const ids=[...validateTask(task).keys()];
 assert(exact(turn,['turnId','source','state','allowedRequestIds']),'TURN_SCHEMA');
 assert(typeof turn.turnId==='string'&&turn.turnId.length>0&&turn.source==='HOST_CONFIRMED_STRUCTURED_SELECTION','TRUSTED_TURN_REQUIRED');
 assert(['CONFIRMED','UNRESOLVED'].includes(turn.state)&&Array.isArray(turn.allowedRequestIds),'TURN_STATE');
 const allowed=turn.allowedRequestIds;assert(new Set(allowed).size===allowed.length&&allowed.every(x=>ids.includes(x)),'TURN_SCOPE');
 assert(turn.state==='CONFIRMED'?allowed.length>0:allowed.length===0,'TURN_SCOPE_STATE');
 const items=legalMenu(task).filter(x=>x.proposal.requestIds.every(id=>allowed.includes(id)));
 const scopeDigest=digest({task,turn});return {scopeDigest,allowedRequestIds:[...allowed],state:turn.state,menu:items};
}
export function choose(task,turn,reply){
 const a=authorize(task,turn);
 assert(exact(reply,['choice'])&&typeof reply.choice==='string','CHOICE_SCHEMA');
 const item=a.menu.find(x=>x.choice===reply.choice);assert(item,'CHOICE_OUTSIDE_TURN_SCOPE');
 const calls=bind(task,item.proposal);assert(calls.every(x=>a.allowedRequestIds.includes(x.requestId)),'NATIVE_SCOPE');
 return {scopeDigest:a.scopeDigest,proposal:structuredClone(item.proposal),calls,origin:'MODEL_SELECTED_TURN_SCOPED_MENU'};
}
// Record completed receipts before projecting or screening. An unknown child outcome is never reported as zero calls.
export function executeGuarded(task,turn,reply,invoke,{projector=project}={}){
 let sel;try{sel=choose(task,turn,reply)}catch(e){return {status:'REJECT_BEFORE_EXECUTION',reason:e.message,attemptedCalls:0,completedCalls:0,calls:0,effects:0,receipts:[]}}
 if(!sel.calls.length)return {status:'ASK',...sel,attemptedCalls:0,completedCalls:0,calls:0,effects:0,receipts:[]};
 const receipts=[];let attempted=0,effects=0;
 // Dispatch one allowed request per child; preserve each completed receipt on subsequent failure.
 for(const c of sel.calls){
  attempted++;let h;
  try{h=invoke({action:'PROPOSE',focus:sel.proposal.focus,requestIds:[c.requestId]});
    assert(h&&h.status==='OBSERVED'&&h.calls===1&&h.effects===0&&Array.isArray(h.receipts)&&h.receipts.length===1,'CHILD_RECEIPT');
    receipts.push(h.receipts[0]);
  }catch(e){return {status:'EXECUTION_OUTCOME_UNCERTAIN',reason:e.message,selection:sel,attemptedCalls:attempted,completedCalls:receipts.length,calls:receipts.length,effects:null,receipts,uncertainCalls:attempted-receipts.length,publishable:false}}
 }
 try{return {status:'OBSERVED',selection:sel,attemptedCalls:attempted,completedCalls:receipts.length,calls:receipts.length,effects,receipts,projection:projector(task,sel.proposal,receipts)}}
 catch(e){return {status:'POST_EXECUTION_REJECT',reason:e.message,selection:sel,attemptedCalls:attempted,completedCalls:receipts.length,calls:receipts.length,effects,receipts,publishable:false}}
}
export function screenGuarded(task,turn,reply,receipts,draft){const sel=choose(task,turn,reply);return screen(project(task,sel.proposal,receipts),draft)}
