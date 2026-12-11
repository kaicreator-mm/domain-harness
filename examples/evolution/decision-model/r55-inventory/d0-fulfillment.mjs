import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const reasons={
 STOCK_UNKNOWN:['UNKNOWN','VERIFY_STOCK','Verify the requested item stock and snapshot.','核实指定商品的库存及快照。'],
 BOOK_INPUT_INVALID:['REJECT','CORRECT_INPUT','Correct the invalid item or requested quantity.','纠正无效商品或请求数量。'],
 ISBN_RULE_UNRESOLVED:['UNKNOWN','VERIFY_RULE','Verify the applicable ISBN rule revision.','核实适用ISBN规则版本。']
};
// Caller supplies the verified receipt and host-world digest; no stock mutation.
export function renderFulfillment(row,native,receipt,worldDigest){
 const lang=row.task.language,r=row.task.request;
 assert(['en','zh'].includes(lang)&&lang===row.language,'LANGUAGE');
 assert(typeof worldDigest==='string'&&/^[a-f0-9]{64}$/.test(worldDigest),'WORLD_DIGEST');
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',
 evidence:{requestDigest:digest(r),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;
  assert(v&&v.isbn===r.isbn&&typeof v.resource==='string'&&v.resource.startsWith(row.hostScope+':'),'ITEM_SCOPE');
  assert(Number.isSafeInteger(r.quantity)&&r.quantity>0&&Number.isSafeInteger(v.stock)&&v.stock>=0&&Number.isSafeInteger(v.version)&&v.version>=0,'QUANTITY_VERSION');
  const shortage=Math.max(0,r.quantity-v.stock),possiblePartial=Math.min(r.quantity,v.stock);
  assert.equal(shortage+possiblePartial,r.quantity);
  const facts={isbn:v.isbn,resource:v.resource,stock:v.stock,version:v.version,shortage,possiblePartial,reservation:'NOT_GRANTED'};
  assert.deepEqual(receipt,{...base,facts},'RECEIPT_BINDING');
  const action=shortage===0?'REPORT_FULL_QUANTITY_POSSIBLE':possiblePartial>0?'REPORT_PARTIAL_POSSIBLE':'REPORT_NO_STOCK';
  return {...base,language:lang,action,facts,requestedQuantity:r.quantity,
   text:lang==='en'?'Synthetic stock snapshot: '+v.isbn+', requested '+r.quantity+', stock '+v.stock+', possible quantity '+possiblePartial+', shortage '+shortage+'. No reservation granted.':'模拟库存快照：'+v.isbn+'，需求 '+r.quantity+'，库存 '+v.stock+'，可满足 '+possiblePartial+'，缺口 '+shortage+'。未授予库存预留权限。'};
 }
 assert(!Object.hasOwn(native,'value'),'NONCOMPLETE_VALUE');
 const code=native.reason?.code,m=reasons[code];assert(m&&m[0]===native.status,'REASON_STATUS');
 assert.deepEqual(receipt,{...base,reasonCode:code},'RECEIPT_BINDING');
 return {...base,language:lang,action:m[1],reasonCode:code,text:m[lang==='en'?2:3]};
}
