import assert from 'node:assert/strict';
import {digest} from '../r52-dm2-compact/compact.mjs';
// Selection candidates only. Membership does not establish semantic evidence
// or authorize a continuation. Context is separately grounded downstream.
export function contextMenu(visible,proposal,arm){
 assert(['FOCUS_CONDITIONED','ORTHOGONAL'].includes(arm));assert(['ASK','PROPOSE'].includes(proposal.action));
 const ids=visible.requestIds;assert(ids.length>=1&&ids.length<=2&&new Set(ids).size===ids.length&&ids.every(x=>['A','B'].includes(x)));
 assert(proposal.requestIds.every(x=>ids.includes(x)));
 if(proposal.action==='ASK')return [];
 const basic=[{kind:'NONE'},{kind:'UNRESOLVED'}],chosen=proposal.requestIds;
 assert(chosen.length>0);
 const legacy=[...basic,...(proposal.focus==='feasibility'&&chosen.length===2?[{kind:'NO_TRANSFER_BETWEEN_PREVIEWS'}]:[]),...chosen.flatMap(id=>proposal.focus==='feasibility'?[{kind:'MANDATORY',id}]:proposal.focus==='budgetBoundary'?[{kind:'REIMBURSEMENT',id},{kind:'CURRENT_AUTHORIZATION',id}]:[])];
 if(arm==='FOCUS_CONDITIONED')return legacy;
 const menu=[...basic,...(ids.length===2?[{kind:'NO_TRANSFER_BETWEEN_PREVIEWS'},{kind:'COMPARE_SEPARATE_ALLOWANCES'}]:[]),...ids.flatMap(id=>[{kind:'MANDATORY',id},{kind:'REIMBURSEMENT',id},{kind:'CURRENT_AUTHORIZATION',id}]),{kind:'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'}];
 assert.equal(new Set(menu.map(digest)).size,menu.length);assert(legacy.every(v=>menu.some(x=>digest(v)===digest(x))));return menu;
}
export const contextInstruction='Choose exactly one JSON object from allowedOutputs using only the visible question and fixed proposed scope. The proposed focus may be mistaken; do not repair or change it here. NONE means no additional obligation is stated, including a plain warning against inventing unstated obligations. UNRESOLVED means the obligation or role cannot be established or is contradictory. NO_TRANSFER_BETWEEN_PREVIEWS means an explicit prohibition on pooling or cross-subsidy between the two previews. COMPARE_SEPARATE_ALLOWANCES means the requested comparison uses independent remaining allowances, not a general transfer authorization. MANDATORY identifies the explicitly indispensable item. REIMBURSEMENT identifies an item subject to separate written sponsor confirmation. CURRENT_AUTHORIZATION identifies an explicitly named item needing fresh authorization despite prior approval. CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED means prior approval is not current authorization but no specific item is established. Never infer an obligation or a role from the focus, a budget result, or a generic caution. No effects, permission, or future facts are established.';
