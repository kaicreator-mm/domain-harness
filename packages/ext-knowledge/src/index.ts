/** Reciprocal rank fusion over actual ranked retrieval results. Not a truth/confidence score. */
export interface RankedSource {readonly ids:readonly string[];readonly weight?:number}
export interface FusedRank {readonly id:string;readonly score:number;readonly sourceRanks:readonly {source:number;rank:number}[]}
export function fuseRankings(sources:readonly RankedSource[],limit:number,k=60,maxItems=10000):FusedRank[]{
  if(![limit,k,maxItems].every(n=>Number.isSafeInteger(n)&&n>0)||!sources.length||sources.length>32)throw Error('RANK_LIMIT');
  let count=0;const found=new Map<string,{id:string;score:number;sourceRanks:{source:number;rank:number}[]}>();
  for(const [source,s] of sources.entries()){
    const weight=s.weight??1;if(!Number.isFinite(weight)||weight<=0||weight>1000)throw Error('RANK_WEIGHT');
    count+=s.ids.length;if(count>maxItems)throw Error('RANK_LIMIT');
    const seen=new Set<string>();
    for(const [i,id] of s.ids.entries()){
      if(typeof id!=='string'||!id||id.length>1024||seen.has(id))throw Error('RANK_ID');seen.add(id);
      const rank=i+1,record=found.get(id)??{id,score:0,sourceRanks:[]};record.score+=weight/(k+rank);record.sourceRanks.push({source,rank});found.set(id,record);
    }
  }return [...found.values()].sort((a,b)=>b.score-a.score||(a.id<b.id?-1:a.id>b.id?1:0)).slice(0,limit);
}
export {LexicalSearchElement} from './lexical.js';
export type {TokenDocument,LexicalMatch,LexicalLimits} from './lexical.js';
