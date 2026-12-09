// Composable evidence policies; no reference-label access. null means abstain, not IRRELEVANT.
const I='IRRELEVANT', S='SUPPORT', O='OPPOSE', U='UNCERTAIN';
export const policies=Object.freeze({
 RULE_ONLY:(r,m)=>r,
 MODEL_ONLY:(r,m)=>m??null,
 RULE_PRIORITY_FILL:(r,m)=>r===I?(m??I):r,
 AGREEMENT_OR_ABSTAIN:(r,m)=>m==null?r:r===m?r:null,
 RULE_PRIORITY_OPPOSE_FILL:(r,m)=>r===I&&m===O?O:r,
 RULE_PRIORITY_DISAGREEMENT_ABSTAIN:(r,m)=>r!==I&&m!=null&&m!==I&&r!==m?null:r,
});
export function resolveClaim(vector){
 if(vector.includes(null))return 'ABSTAIN';
 const s=new Set(vector);
 if(s.has(S)&&s.has(O))return 'CONFLICT';
 if(s.has(O)||s.has(U))return 'UNRESOLVED';
 return s.has(S)?'SUPPORTED':'INSUFFICIENT';
}
export function applyPolicy(name,rule,model){
 const fn=policies[name];if(!fn)throw Error('UNKNOWN_POLICY');
 if(!Array.isArray(rule)||!rule.every(x=>[I,S,O,U].includes(x)))throw Error('BAD_RULE_VECTOR');
 if(model!=null&&(!Array.isArray(model)||model.length!==rule.length||!model.every(x=>[I,S,O,U].includes(x))))throw Error('BAD_MODEL_VECTOR');
 return rule.map((r,i)=>fn(r,model?.[i]??null));
}
