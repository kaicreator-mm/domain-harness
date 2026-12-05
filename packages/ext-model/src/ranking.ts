import {cosineSimilarity} from './embedding-decision.js';
import type {EmbeddingElement} from './embedding-decision.js';
export interface VectorCandidate {readonly id:string;readonly vector:readonly number[]}
export interface SimilarityRank {readonly id:string;readonly score:number}
/** Bounded exact cosine ranking, not cross-encoder reranking or probability. */
export function rankVectors(query:readonly number[],candidates:readonly VectorCandidate[],limit:number):SimilarityRank[]{
  if(!query.length||query.length>2048||!Number.isSafeInteger(limit)||limit<1||limit>1000||!candidates.length||candidates.length>1000)throw Error('VECTOR_RANK_LIMIT');
  const ids=new Set<string>();
  const scores=candidates.map(c=>{
    if(typeof c.id!=='string'||!c.id||c.id.length>1024||ids.has(c.id))throw Error('VECTOR_RANK_ID');
    ids.add(c.id);return {id:c.id,score:cosineSimilarity(query,c.vector)};
  });
  return scores.sort((a,b)=>b.score-a.score||(a.id<b.id?-1:a.id>b.id?1:0)).slice(0,limit);
}
export interface TextCandidate {readonly id:string;readonly text:string}
export interface TextRankingResult {readonly model:string;readonly responseSha256:string;readonly ranks:readonly SimilarityRank[];readonly providerUsage?:{readonly input:number;readonly total:number}}
/** 一次批量 embedding + cosine 组合；宿主授权输入、选择阈值，非真正 cross-encoder。 */
export class EmbeddingRankElement{
  constructor(private readonly embedding:EmbeddingElement){}
  async rank(query:string,candidates:readonly TextCandidate[],limit:number,signal?:AbortSignal):Promise<TextRankingResult>{
    if(typeof query!=='string'||!query.trim()||!candidates.length||candidates.length>63||!Number.isSafeInteger(limit)||limit<1||limit>63)throw Error('TEXT_RANK_INPUT');
    const ids=new Set<string>();
    for(const c of candidates){if(typeof c.id!=='string'||!c.id||c.id.length>1024||ids.has(c.id)||typeof c.text!=='string'||!c.text.trim())throw Error('TEXT_RANK_INPUT');ids.add(c.id);}
    const result=await this.embedding.embed([query,...candidates.map(c=>c.text)],signal);
    const ranks=rankVectors(result.vectors[0]!,candidates.map((c,i)=>({id:c.id,vector:result.vectors[i+1]!})),limit);
    return {model:result.model,responseSha256:result.responseSha256,ranks,...(result.providerUsage?{providerUsage:result.providerUsage}:{})};
  }
}
