import type {HttpElement} from './standard-http.js';
import type {WorkflowTransport} from './standard-external-workflow.js';
import {parseJson} from './model-json.js';
/** HTTP 传输；凭据由可信宿主提供，不属于 Workflow 证据。
 * @dhKind function
 * @dhCapability workflow
 */
export function httpWorkflowTransport(http:HttpElement,url:string,headers?:Readonly<Record<string,string>>):WorkflowTransport{
  return async(q,signal)=>{
    const response=await http.request({url,method:'POST',headers:{...headers,'content-type':'application/json'},body:JSON.stringify(q)},signal);
    if(response.status!==200)throw Error('WORKFLOW_HTTP_UNPROVEN');
    return parseJson(response.body,65536);
  };
}
