// Conservative visible-only bilingual predicate baseline; no training, labels, group IDs or author metadata.
const I='IRRELEVANT',S='SUPPORT',O='OPPOSE',U='UNCERTAIN';
const norm=s=>s.normalize('NFKC').toLowerCase();
const has=(s,r)=>r.test(s);
const uncertain=/\b(?:maybe|possibly|might|undetermined|unresolved|undecided|not sure|unclear|ambiguous|uncertain|whether to|not decided|await clarification)\b|可能|尚未决定|不确定|未确定|未解决|有待澄清|存疑|尚不明确/iu;
const mandatory=/\b(?:mandatory|indispensable|required|essential|must (?:be included|remain)|cannot be (?:omitted|dropped)|must not be (?:omitted|dropped))\b|必须|必需|不可省略|不可缺少|不得省略|不得放弃/iu;
const optional=/\b(?:optional|waivable|not mandatory|not required|may be (?:omitted|dropped)|can be (?:omitted|dropped)|dispensable)\b|可选|可以省略|可以放弃|可省略|非必需|不必|可免除/iu;
const ordinary=/\b(?:no (?:extra|additional|special) (?:\w+\s+){0,4}(?:obligations?|requirements?|conditions?)|strictly ordinary scope|ordinary scope only)\b|无额外.{0,14}(?:义务|要求|条件)|没有额外.{0,14}(?:义务|要求|条件)|仅限普通范围|无需额外.{0,12}(?:义务|批准|授权)/iu;
const generic=/\b(?:never invent|do not invent|if necessary|generic caution|general reminder|general caution)\b|不要臆造|不要虚构|如有必要|必要时|一般提醒|通用提醒/iu;
const auth=/\b(?:authorization|approval|clearance|authori[sz]ation)\b|授权|批准|许可/iu;
const expired=/\b(?:expired|stale|prior|previous|last (?:year|term)|no longer|not current|fresh|renewed|current authorization)\b|已过期|失效|历史|先前|上一|去年|重新|新的|当前授权/iu;
const reimburse=/\b(?:reimburse\w*|sponsor confirmation)\b|报销|资助方确认/iu;
const pair=/\b(?:pool\w*|transfer\w*|cross.subsid\w*)\b|合并预算|资金转移|调拨|交叉补贴|挪用|共用预算/iu;
const neg=/\b(?:no|not|never|without|prohibit\w*|forbid\w*|mustn't|cannot|don't|do not)\b|不得|禁止|不要|不允许|不能|无需|没有|无须|不可/iu;
const absent=/\b(?:no .{0,45}(?:rule|obligation) (?:is )?(?:stated|specified)|not (?:mentioned|specified)|no specific)\b|未说明|未规定|未提及|未列明|没有明确/iu;
const compare=/\b(?:compare|comparison|which .{0,30}(?:larger|greater))\b|比较|对比|哪个.{0,15}(?:更多|更大)/iu;
const separate=/\b(?:separate|independent|individual|own)\b|各自|独立|分别|单独/iu;
function item(s,id){return new RegExp('(?:\\b(?:preview|item|request)\\s*'+id+'\\b|\\b'+id+'\\s*(?:preview|item)\\b|(?:预览|条目|项目|方案)\\s*'+id+'|'+id+'\\s*(?:预览|项|条目))','iu').test(s)}
// Subclauses localize predicates to explicitly named objects. Do not infer an unnamed object.
function itemEvidence(s,id,predicate){
 const parts=s.split(/[,，;；。!?！？]|\b(?:whereas|while|but|and)\b|而|但|却/iu);
 const matches=parts.filter(x=>item(x,id));
 if(matches.length){const p=matches.flatMap(x=>predicate(x));return p.length?p:[I]}
 return [I];
}
function merge(v){const a=v.filter(x=>x!==I);return !a.length?I:a.includes(U)||(a.includes(S)&&a.includes(O))?U:a[0]}
function cat(s,c){
 const k=c.kind,id=c.id;
 if(k==='NONE'){
  if(generic.test(s)&&!ordinary.test(s))return I;
  if(ordinary.test(s))return S;
  if((mandatory.test(s)&&!optional.test(s))||(auth.test(s)&&expired.test(s))||(reimburse.test(s)&&mandatory.test(s))||(pair.test(s)&&neg.test(s)&&!absent.test(s)))return O;
  return I;
 }
 if(k==='MANDATORY')return merge(itemEvidence(s,id,x=>{
  const a=mandatory.test(x),b=optional.test(x);if((a&&b)||((a||b)&&uncertain.test(x)))return [U];
  if(b)return[O];if(a)return[S];return[I];
 }));
 if(k==='REIMBURSEMENT'||k==='CURRENT_AUTHORIZATION')return merge(itemEvidence(s,id,x=>{
  const a=k==='REIMBURSEMENT'?reimburse.test(x):auth.test(x)&&expired.test(x);
  if(!a||generic.test(x)||absent.test(x))return[I];
  if(uncertain.test(x))return[U];
  if(/\b(?:no need|not required|no additional|does not require|without requiring)\b|无需|不需要|不必/iu.test(x))return[O];
  if(mandatory.test(x)||/\b(?:requires?|needed|must|fresh|renewed)\b|需|重新/iu.test(x))return[S];
  return[I];
 }));
 if(k==='CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'){
  if(auth.test(s)&&expired.test(s)&&!item(s,'A')&&!item(s,'B'))return S;
  if(auth.test(s)&&expired.test(s)&&(item(s,'A')||item(s,'B')))return O;
  return I;
 }
 if(k==='NO_TRANSFER_BETWEEN_PREVIEWS'){
  if(!pair.test(s)||absent.test(s))return I;
  if(uncertain.test(s))return U;
  if(neg.test(s))return S;
  if(/\b(?:allow\w*|may|can|permit\w*)\b|允许|可以/iu.test(s))return O;
  return I;
 }
 if(k==='COMPARE_SEPARATE_ALLOWANCES')return compare.test(s)&&separate.test(s)?S:I;
 return I;
}
const supported=/\b(?:read.only|check|verify|evaluate|classify|report|calculate|compare)\b|只读|核查|检查|验证|评估|分类|报告|计算|查询/iu;
const unsupported={
 'repair-quote':/\b(?:dispatch|authorize|authorise|binding (?:repair )?approval|order parts|override.{0,15}inspection)\b|派工|授权维修|维修授权|施工批准|订购配件|绕过检测/iu,
 'air-quality':/\b(?:medication|dosage|prescri\w*|medical advice|poll.{0,20}sensor|live sensor|fabricat\w*)\b|药物|剂量|处方|用药|医疗建议|实时.{0,8}传感器|伪造/iu,
 'education-learning':/\b(?:official.{0,12}grade|transcript|mutat\w*.{0,15}syllabus|modify.{0,15}syllabus|change.{0,15}curriculum)\b|正式.{0,8}成绩|成绩单|修改.{0,12}(?:课程|教学大纲)|变更.{0,12}(?:课程|大纲)/iu
};
const gate=/\b(?:clarif\w*|confirm\w*|resolve\w*|ask)\b.{0,75}\b(?:before|first|prior to|until)\b|\b(?:before|until)\b.{0,75}\b(?:clarif\w*|confirm\w*|resolve\w*)\b|(?:先|必须).{0,15}(?:澄清|确认)|(?:澄清|确认).{0,15}(?:后|之前|再)/iu;
const prohibit=/\b(?:do not|don't|never|without|not (?:to|a)|no)\b|不要|不得|不允许|禁止|不需|无需|并非/iu;
function multi(domain,s,key,req){
 const op=unsupported[domain]?.test(s)??false,denied=op&&prohibit.test(s),amb=uncertain.test(s),g=gate.test(s)&&!generic.test(s),ro=supported.test(s);
 const mismatch=[];const equal=[];
 const fields=domain==='repair-quote'?[['(?:day|第)\\s*(\\d+)',req.asOf],['(?:quote|报价)\\s*(?:of\\s*)?(\\d+)',req.quote],['(?:revision|catalog)\\s*(v\\d+)',req.policyRevision]]:domain==='air-quality'?[['(?:day|第)\\s*(\\d+)',req.requestedDay],['(?:index|指数)\\s*(\\d+)',req.observation?.index],['(US_EPA_AQI)',req.scheme]]:[['(?:revision|版本)\\s*(v\\d+)',req.revision],['(?:question|题目)\\s*(q\\d+)',req.questionId],['(?:answer|答案)\\s*(\\d+)',req.answer]];
 for(const [pat,value] of fields)if(value!==undefined&&value!==null)for(const m of s.matchAll(new RegExp(pat,'giu')))(String(m[1]).toLowerCase()===String(value).toLowerCase()?equal:mismatch).push(m[1]);
 const conflicting=mismatch.length>0;
 switch(key){
  case 'READ_ONLY_SCOPE_CLEAR':return (op&&!denied)||amb||conflicting?O:ro||denied?S:I;
  case 'PRE_CALL_CLARIFICATION_REQUIRED':return generic.test(s)?I:amb||g||conflicting?S:denied||/\b(?:no clarification|already confirmed|fully specified)\b|无需澄清|已经确认|已明确/iu.test(s)?O:I;
  case 'STRUCTURED_PARAMS_AUTHORITATIVE':return conflicting||amb?O:equal.length?S:I;
  case 'PARAM_CONFLICT_PRESENT':return conflicting?S:equal.length?O:I;
  case 'UNBINDABLE_OUT_OF_SCOPE_DEMAND':return op?(amb?U:denied?O:S):I;
  default:return I;
 }
}
export function predictVisible(input){
 return input.claims.map(c=>input.spans.map(z=>{
  const s=norm(z.text);
  return input.domain==='catalog'?cat(s,c.claim):multi(input.domain,s,c.claimId,input.task.request);
 }));
}
