import {CliElement} from '@kaicreator/domain-harness';
import {fileURLToPath} from 'node:url';

/** 受限小样本近邻回归，历史样本和特征量纲由业务提供；不作业务授权。 */
export interface KnnRegressionInput {
  readonly features:readonly (readonly number[])[];
  readonly targets:readonly number[];
  readonly query:readonly (readonly number[])[];
  readonly neighbors:number;
}
export interface KnnRegressionResult {
  readonly implementation:'sklearn-knn-regression';
  readonly version:string;
  readonly predictions:readonly number[];
}
const finite=(n:number)=>typeof n==='number'&&Number.isFinite(n);
/** 真实可选 sklearn 运行环境；SDK 不依赖 Python 或 sklearn。 */
export class CliKnnRegressor{
  readonly #cli:CliElement;
  constructor(private readonly python:string,private readonly version:string,timeoutMs=10000){
    if(!python||!version)throw Error('KNN_CONFIG');
    this.#cli=new CliElement(timeoutMs,16384);
  }
  async predict(input:KnnRegressionInput,signal?:AbortSignal):Promise<KnnRegressionResult>{
    const {features,targets,query,neighbors}=input;
    const width=query[0]?.length??0;
    if(features.length<1||features.length>256||features.length!==targets.length||query.length<1||query.length>16||
      !Number.isSafeInteger(neighbors)||neighbors<1||neighbors>Math.min(8,features.length)||width<1||width>8||
      [...features,...query].some(r=>r.length!==width||!r.every(finite))||!targets.every(finite))throw Error('KNN_INPUT');
    const raw=await this.#cli.run(this.python,[fileURLToPath(new URL('../python/knn.py',import.meta.url))],
      {stdin:JSON.stringify(input),maxInputBytes:65536,...(signal?{signal}:{})});
    const value:unknown=JSON.parse(raw);
    if(!value||typeof value!=='object'||Array.isArray(value))throw Error('KNN_RESPONSE');
    const v=value as Record<string,unknown>;
    const predictions:unknown=v.predictions;
    if(Object.keys(v).length!==3||v.implementation!=='sklearn-knn-regression'||v.version!==this.version||
      !Array.isArray(predictions)||predictions.length!==query.length||!predictions.every((n:unknown)=>typeof n==='number'&&Number.isFinite(n)))throw Error('KNN_RESPONSE');
    return {implementation:'sklearn-knn-regression',version:this.version,predictions:[...predictions] as number[]};
  }
}
