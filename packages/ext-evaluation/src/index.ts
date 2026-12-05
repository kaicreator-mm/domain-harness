import {createHash} from 'node:crypto';
export interface ClassificationPair {readonly expected:string;readonly predicted:string}
export interface ClassMetric {readonly label:string;readonly support:number;readonly precision:number;readonly recall:number;readonly f1:number}
/** 由调用者提供独立标签；零分母指标为零，不推断真实标签。 */
export function classificationMetrics(pairs:readonly ClassificationPair[],labels:readonly string[],maxRows=100000){
  if(!Number.isSafeInteger(maxRows)||maxRows<1||maxRows>1000000||!pairs.length||pairs.length>maxRows||!labels.length||labels.length>128||new Set(labels).size!==labels.length||labels.some(x=>typeof x!=='string'||!x||x.length>256))throw Error('EVALUATION_LIMIT');
  const index=new Map(labels.map((l,i)=>[l,i])),matrix=labels.map(()=>labels.map(()=>0));let correct=0;
  for(const p of pairs){
    const a=index.get(p.expected),b=index.get(p.predicted);if(a===undefined||b===undefined)throw Error('EVALUATION_LABEL');
    matrix[a]![b]!++;if(a===b)correct++;
  }
  const metrics:ClassMetric[]=labels.map((label,i)=>{
    const tp=matrix[i]![i]!,support=matrix[i]!.reduce((a,b)=>a+b,0),predicted=matrix.reduce((a,b)=>a+b[i]!,0);
    const precision=predicted?tp/predicted:0,recall=support?tp/support:0;
    return {label,support,precision,recall,f1:precision+recall?2*precision*recall/(precision+recall):0};
  });
  return {count:pairs.length,labels:[...labels],matrix,accuracy:correct/pairs.length,macroF1:metrics.reduce((a,b)=>a+b.f1,0)/metrics.length,perClass:metrics};
}
export interface DatasetRow<T>{readonly id:string;readonly group:string;readonly value:T}
/** 按稳定 group hash 划分；同一组不会跨集合，不保证精确比例或类别平衡。 */
export function splitDataset<T>(rows:readonly DatasetRow<T>[],seed:string,validationFraction:number,testFraction:number,maxRows=100000){
  if(!Number.isSafeInteger(maxRows)||maxRows<1||maxRows>1000000||rows.length>maxRows||typeof seed!=='string'||!seed||seed.length>1024||![validationFraction,testFraction].every(x=>Number.isFinite(x)&&x>=0)||validationFraction+testFraction>=1)throw Error('DATASET_LIMIT');
  const ids=new Set<string>(),groups=new Map<string,'train'|'validation'|'test'>(),out={train:[] as DatasetRow<T>[],validation:[] as DatasetRow<T>[],test:[] as DatasetRow<T>[]};
  for(const row of rows){
    if(typeof row.id!=='string'||!row.id||row.id.length>1024||ids.has(row.id)||typeof row.group!=='string'||!row.group||row.group.length>1024)throw Error('DATASET_ID');ids.add(row.id);
    let set=groups.get(row.group);
    if(!set){const ratio=createHash('sha256').update(JSON.stringify([seed,row.group])).digest().readUInt32BE(0)/4294967296;
      set=ratio<testFraction?'test':ratio<testFraction+validationFraction?'validation':'train';groups.set(row.group,set);}
    out[set].push(row);
  }return out;
}
