/** 通用 HTTP 调用的有限字节、时间及可信端点策略。
 * @dhKind type
 * @dhCapability http
 */
export interface HttpLimits {
  readonly requestBytes: number;
  readonly responseBytes: number;
  readonly timeoutMs: number;
  readonly allowTrustedHttp?: boolean;
}
/** 由可信宿主指定的 HTTP 请求。
 * @dhKind type
 * @dhCapability http
 */
export interface HttpRequest {
  readonly url: string;
  readonly method: 'GET' | 'POST';
  readonly headers?: Readonly<Record<string,string>>;
  readonly body?: string;
}
/** 实际 HTTP 状态与有界 UTF-8 响应；非成功状态不等于传输失败。
 * @dhKind type
 * @dhCapability http
 */
export interface HttpResponse {
  readonly status: number;
  readonly body: string;
}
function limit(value:number):boolean {
  return Number.isSafeInteger(value)&&value>0;
}
function endpoint(input:string,allowHttp:boolean):URL {
  let url:URL;
  try{url=new URL(input);}catch{throw Error('HTTP_INVALID_REQUEST');}
  if(url.username||url.password||url.hash||!(url.protocol==='https:'||
    (allowHttp&&url.protocol==='http:')))throw Error('HTTP_INVALID_REQUEST');
  return url;
}
// 模型与通用 HTTP 复用同一请求及响应读取路径；模型保留原先非成功状态不读取内容的语义。
export async function requestHttp(limits:HttpLimits,input:HttpRequest,signal:AbortSignal,model=false):Promise<HttpResponse>{
  if(signal.aborted)throw Error('HTTP_CANCELLED');
  const url=endpoint(input.url,limits.allowTrustedHttp===true);
  if(input.method!=='GET'&&input.method!=='POST'||input.method==='GET'&&input.body!==undefined||
    input.body!==undefined&&typeof input.body!=='string')throw Error('HTTP_INVALID_REQUEST');
  if(input.body!==undefined&&Buffer.byteLength(input.body)>limits.requestBytes)throw Error('HTTP_BYTE_LIMIT');
  let response:Response;
  try{
    response=await fetch(url,{method:input.method,...(input.headers===undefined?{}:{headers:input.headers}),
      ...(input.body===undefined?{}:{body:input.body}),signal,redirect:'manual'});
  }catch{throw Error(signal.aborted?'HTTP_CANCELLED':'HTTP_TRANSPORT_FAILED');}
  if(model&&!response.ok){
    await response.body?.cancel();
    return {status:response.status,body:''};
  }
  const length=response.headers.get('content-length');
  if(length!==null&&(!/^\d+$/.test(length)||Number(length)>limits.responseBytes)){
    await response.body?.cancel();throw Error('HTTP_BYTE_LIMIT');
  }
  if(!response.body){
    if(model)throw Error('MODEL_INVALID_RESPONSE');
    return {status:response.status,body:''};
  }
  const reader=response.body.getReader(),decoder=new TextDecoder('utf-8',{fatal:true});
  let body='',bytes=0;
  try{
    for(;;){
      const part=await reader.read();
      if(part.done)break;
      bytes+=part.value.byteLength;
      if(bytes>limits.responseBytes)throw Error('HTTP_BYTE_LIMIT');
      try{body+=decoder.decode(part.value,{stream:true});}catch{throw Error('HTTP_INVALID_RESPONSE');}
    }
    try{body+=decoder.decode();}catch{throw Error('HTTP_INVALID_RESPONSE');}
    if(signal.aborted)throw Error('HTTP_CANCELLED');
    return {status:response.status,body};
  }finally{try{await reader.cancel();}finally{reader.releaseLock();}}
}
// 仅暴露稳定错误码，底层网络异常及其 cause 可能含宿主凭据或 URL，不向调用者传播。
function publicHttpError(error:unknown,cancelled:boolean,timedOut:boolean):Error {
  if(cancelled)return Error('HTTP_CANCELLED');
  if(timedOut)return Error('HTTP_TIMEOUT');
  return Error(error instanceof Error&&/^HTTP_[A-Z_]+$/.test(error.message)?error.message:'HTTP_TRANSPORT_FAILED');
}
/** 通用有界 HTTP Element；由宿主选择可信端点，不重试、不跟随重定向。
 * @dhKind standard-element
 * @dhCapability http
 */
export class HttpElement {
  readonly #limits:HttpLimits;
  constructor(limits:HttpLimits){
    if(!limit(limits.requestBytes)||!limit(limits.responseBytes)||!limit(limits.timeoutMs)||
      limits.timeoutMs>2147483647||
      limits.allowTrustedHttp!==undefined&&typeof limits.allowTrustedHttp!=='boolean')throw Error('HTTP_INVALID_LIMIT');
    this.#limits=Object.freeze({...limits});
  }
  public async request(input:HttpRequest,signal?:AbortSignal):Promise<HttpResponse>{
    if(signal?.aborted)throw Error('HTTP_CANCELLED');
    const timer=AbortSignal.timeout(this.#limits.timeoutMs);
    const abort=signal?AbortSignal.any([signal,timer]):timer;
    try{return await requestHttp(this.#limits,input,abort);}
    catch(error){
      throw publicHttpError(error,signal?.aborted===true,timer.aborted);
    }
  }
}
