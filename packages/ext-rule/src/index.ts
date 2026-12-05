import {isDeepStrictEqual} from 'node:util';
/** 可审计的等值与有限集合匹配；缺失字段不匹配，不执行代码。 */
export type RuleScalar=string|number|boolean|null;
export type RuleCondition=Readonly<{field:string;values:readonly RuleScalar[]}>;
export interface DecisionRow<T>{readonly id:string;readonly when:readonly RuleCondition[];readonly then:T}
export interface RuleConflict {readonly first:string;readonly second:string}
const scalar=(v:unknown):v is RuleScalar=>v===null||typeof v==='boolean'||typeof v==='string'||typeof v==='number'&&Number.isFinite(v);
function validate<T>(rows:readonly DecisionRow<T>[],maxRows:number){
  if(!Number.isSafeInteger(maxRows)||maxRows<1||maxRows>256||rows.length>maxRows)throw Error('RULE_LIMIT');
  const ids=new Set<string>();
  for(const r of rows){
    if(!r.id||ids.has(r.id)||r.id.length>256||r.when.length>32)throw Error('RULE_ROW');ids.add(r.id);
    const fields=new Set<string>();
    for(const c of r.when){
      if(!c.field||c.field.length>256||fields.has(c.field)||!c.values.length||c.values.length>64||!c.values.every(scalar))throw Error('RULE_CONDITION');
      fields.add(c.field);
    }
  }
}
/** 仅合取等值集合的静态重叠；不把一般表达式不可满足性冒充完整证明。 */
export function findRuleConflicts<T>(rows:readonly DecisionRow<T>[],maxRows=128):RuleConflict[]{
  validate(rows,maxRows);const out:RuleConflict[]=[];
  for(let i=0;i<rows.length;i++)for(let j=i+1;j<rows.length;j++){
    const a=rows[i]!,b=rows[j]!;
    if(isDeepStrictEqual(a.then,b.then))continue;
    if(a.when.every(c=>{const other=b.when.find(v=>v.field===c.field);return !other||c.values.some(v=>other.values.includes(v));}))out.push({first:a.id,second:b.id});
  }return out;
}
/** 仅从自有数据字段匹配；返回所有命中，业务显式处理多规则结果。 */
export function matchDecisionRows<T>(rows:readonly DecisionRow<T>[],facts:Readonly<Record<string,RuleScalar>>,maxRows=128):readonly DecisionRow<T>[]{
  validate(rows,maxRows);
  return rows.filter(r=>r.when.every(c=>{
    const f=Object.getOwnPropertyDescriptor(facts,c.field);return !!f&&'value' in f&&scalar(f.value)&&c.values.includes(f.value);
  }));
}
