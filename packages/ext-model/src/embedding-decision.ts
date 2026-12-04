import {HttpElement} from '@kaicreator/domain-harness';
import type {TypedDecisionAdapter,TypedDecisionProjection,TypedDecisionResult} from '@kaicreator/domain-harness';
import {createHash} from 'node:crypto';

/** 宿主固定兼容 embeddings 的可信端点、配置身份与语义映射；不是权重版本证明。 */
export interface EmbeddingDecisionProfile {
  readonly id:string;readonly revision:string;readonly endpoint:string;readonly model:string;readonly dimensions:number;
  readonly limits:TypedDecisionAdapter['limits'];
  readonly credential:()=>string;
  readonly projectQuery:(projection:TypedDecisionProjection)=>string;
  readonly minimumSimilarity:number;readonly minimumMargin:number;
}
export interface EmbeddingDecisionObservation {
  readonly model:string;readonly responseSha256:string;
  readonly input:readonly string[];readonly vectors:readonly (readonly number[])[];
  readonly scores:readonly number[];readonly result:TypedDecisionResult;
  readonly providerUsage?:{readonly input:number;readonly total:number};
}
const record=(v:unknown):v is Record<string,unknown>=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
/** 计算真实向量余弦相似度，不解释为校准概率。 */
export function cosineSimilarity(a:readonly number[],b:readonly number[]):number{
  if(!a.length||a.length!==b.length||!a.every(finite)||!b.every(finite))throw Error('EMBEDDING_VECTOR');
  const na=Math.hypot(...a),nb=Math.hypot(...b);
  if(!Number.isFinite(na)||!Number.isFinite(nb)||na===0||nb===0)throw Error('EMBEDDING_VECTOR');
  return a.reduce((s,n,i)=>s+(n/na)*(b[i]!/nb),0);
}
/** 一次真实非对话向量请求，候选选择有界且可弃权；无隐式重试、工具调用或授权。 */
export class HttpEmbeddingDecisionAdapter implements TypedDecisionAdapter{
  readonly id:string;readonly revision:string;readonly limits:TypedDecisionAdapter['limits'];
  readonly scoreSemantics='cosine similarity, not calibrated probability';
  readonly #profile:EmbeddingDecisionProfile;
  readonly #http:HttpElement;
  constructor(profile:EmbeddingDecisionProfile,private readonly observe?:(value:EmbeddingDecisionObservation)=>void){
    const url=new URL(profile.endpoint);
    if(url.protocol!=='https:'||url.username||url.password||!profile.id||!profile.revision||!profile.model||
      !Number.isSafeInteger(profile.dimensions)||profile.dimensions<1||profile.dimensions>2048||
      !finite(profile.minimumSimilarity)||profile.minimumSimilarity<0||profile.minimumSimilarity>1||
      !finite(profile.minimumMargin)||profile.minimumMargin<=0||profile.minimumMargin>1)throw Error('EMBEDDING_PROFILE');
    this.id=profile.id;this.revision=profile.revision;this.limits=Object.freeze({...profile.limits});
    this.#profile=Object.freeze({...profile,limits:this.limits});
    this.#http=new HttpElement(this.limits);
  }
  async infer(projection:TypedDecisionProjection,signal:AbortSignal):Promise<TypedDecisionResult>{
    const p=this.#profile;
    if(signal.aborted)throw Error('EMBEDDING_CANCELLED');
    const query=p.projectQuery(projection);
    if(typeof query!=='string'||!query.trim()||projection.candidates.length<1||projection.candidates.length>16)throw Error('EMBEDDING_INPUT');
    const input=[query,...projection.candidates.map(c=>c.definition)];
    const credential=p.credential();
    if(!credential||credential.length>8192||/[\r\n]/u.test(credential))throw Error('EMBEDDING_CREDENTIAL');
    const response=await this.#http.request({url:p.endpoint,method:'POST',headers:{authorization:'Bearer '+credential,'content-type':'application/json'},
      body:JSON.stringify({model:p.model,input,dimensions:p.dimensions})},signal);
    if(response.status!==200)throw Error('EMBEDDING_PROVIDER_FAILED');
    const raw:unknown=JSON.parse(response.body);
    if(!record(raw)||raw.model!==p.model||!Array.isArray(raw.data)||raw.data.length!==input.length)throw Error('EMBEDDING_RESPONSE');
    const vectors:(readonly number[])[]=new Array(input.length);
    for(const entry of raw.data as unknown[]){
      if(!record(entry)||typeof entry.index!=='number'||!Number.isSafeInteger(entry.index)||entry.index<0||entry.index>=input.length||
        vectors[entry.index]!==undefined||!Array.isArray(entry.embedding)||entry.embedding.length!==p.dimensions||!entry.embedding.every(finite))throw Error('EMBEDDING_RESPONSE');
      vectors[entry.index]=[...entry.embedding] as number[];
    }
    const scores=vectors.slice(1).map(v=>cosineSimilarity(vectors[0]!,v));
    const ordered=scores.map((score,index)=>({score,index})).sort((a,b)=>b.score-a.score);
    const best=ordered[0]!;
    const result:TypedDecisionResult=best.score>=p.minimumSimilarity&&(!ordered[1]||best.score-ordered[1].score>=p.minimumMargin)
      ?{kind:'choice',candidateId:projection.candidates[best.index]!.id,score:best.score}:{kind:'abstain'};
    if(signal.aborted)throw Error('EMBEDDING_CANCELLED');
    const usage=record(raw.usage)&&finite(raw.usage.prompt_tokens)&&finite(raw.usage.total_tokens)&&raw.usage.prompt_tokens>=0&&raw.usage.total_tokens>=raw.usage.prompt_tokens?
      {input:raw.usage.prompt_tokens,total:raw.usage.total_tokens}:undefined;
    this.observe?.(structuredClone({model:p.model,responseSha256:createHash('sha256').update(response.body).digest('hex'),input,vectors,scores,result,...(usage?{providerUsage:usage}:{})}));
    return result;
  }
}
