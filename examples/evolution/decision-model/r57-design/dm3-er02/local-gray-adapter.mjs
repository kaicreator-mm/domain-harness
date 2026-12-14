// Standalone native preparation fixture: bounded read-only preview or ASK.
const ASK=()=>({action:'ask',quantity:null});
function valid(x){
 return x&&typeof x.text==='string'&&x.text.length<=2048&&x.text.trim().length>0&&
 Number.isSafeInteger(x.confirmedUpdatedQuantity)&&x.confirmedUpdatedQuantity>0&&
 Array.isArray(x.allowedActions)&&x.allowedActions.length===2&&x.allowedActions.includes('preview')&&x.allowedActions.includes('ask');
}
export function literalBaseline(i){
 if(!valid(i))return ASK();
 const s=i.text.toLowerCase();
 const request=/preview|show (?:me )?the (?:price|total)|see the total|预览|显示总价|看总价/u.test(s);
 const veto=/\b(?:do not|don't|wait|later|explain|explanation|what does)\b|不要|等等|解释/u.test(s);
 return request&&!veto?{action:'preview',quantity:i.confirmedUpdatedQuantity}:ASK();
}
export function scopedRule(i){
 if(!valid(i))return ASK();
 const original=i.text.normalize('NFKC').toLowerCase();
 // Quoted commands and conditional requests are not current commands.
 if(/["“”「」『』]|\b(?:if|unless|when i confirm|what does|what is)\b|如果|假如|等.*确认/u.test(original))return ASK();
 // Respect explicit later correction, not the earlier mentioned command.
 const parts=original.split(/(?:[;；。.!?！？,，]\s*)(?:actually\b|now\b|现在|其实|改为)/u);
 let s=parts.at(-1).trim();
 // A positive request followed by a denial of explanation is not a preview veto.
 s=s.replace(/,?\s*\bnot (?:an? )?explanation\b[.!]?\s*$/u,'').replace(/[，,]?不是解释[。！]?$/u,'');
 // Recognize a cancelled wait only in an explicit subsequent clause.
 s=s.replace(/^i no longer want to wait\s*;\s*/u,'');
 if(/\b(?:do not|don't|not|wait|later|explain|explanation|hold off|never|rather not|stop|cancel)\b|不要|不想|不用|先等|等等|暂时|晚点|解释|取消/u.test(s))return ASK();
 const request=/preview|show (?:me )?the (?:price|total)|see the total|预览|显示总价|看总价/u.test(s);
 return request?{action:'preview',quantity:i.confirmedUpdatedQuantity}:ASK();
}
// Never accept extra fields as instructions or derive quantity from text.
export function localGrayAdapter(input,{method='scoped',allowExternal=false}={}){
 if(allowExternal!==false||!['literal','scoped'].includes(method))return {status:'HOLD',result:ASK(),externalCalls:0,effects:0};
 if(!input||Object.keys(input).some(k=>!['text','confirmedUpdatedQuantity','allowedActions'].includes(k)))return {status:'HOLD',result:ASK(),externalCalls:0,effects:0};
 const result=(method==='literal'?literalBaseline:scopedRule)(input);
 return {status:'LOCAL_FIXTURE',result,externalCalls:0,effects:0};
}
