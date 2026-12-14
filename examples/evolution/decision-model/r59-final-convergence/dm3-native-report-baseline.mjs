import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
const H=Object.freeze({COMPLETE:'REPORT_ONLY',OBSERVED:'REPORT_ONLY',UNKNOWN:'REQUEST_MISSING_FACT',REJECT:'REVIEW_REJECTION',ASK:'CLARIFY_CRITERION'});
const labels=Object.freeze({tenant:'租户',quote:'报价',ceiling:'上限',approved:'规则通过标记（非业务授权）',ruleId:'规则',station:'站点',index:'指数',day:'观测日',category:'类别',sample:'样本',similar:'相似样本',downstream:'下游样本',starts:'工序起始值',makespan:'工期',solver:'求解器',impact:'受影响工序',isbn:'ISBN',stock:'库存',version:'版本',policyId:'政策',total:'总额',route:'完整路线',distance:'距离',arrival:'到达值',capacity:'容量',commitment:'承诺',topic:'主题',prerequisites:'先修条件',missing:'缺失条件',ready:'就绪',answerCheck:'答案检查',grade:'成绩状态',ticketId:'工单',elapsed:'已用时',threshold:'阈值',escalationCandidate:'升级候选（非实际升级）',externalCommitment:'外部承诺',totalWh:'合计Wh',peakWh:'峰值Wh',thresholdWh:'阈值Wh',exceedanceSlots:'超限槽位',deviceAction:'设备动作',recordedApproval:'审批记录（非认证）',readyForReview:'复核就绪',certification:'认证状态',observedQuoteFacts:'分别记录的报价事实',focus:'评价范围',code:'原生原因代码',message:'原生原因',clarificationQuestion:'原生澄清问题'});
export function renderNativeReport(row){
 if(!Object.hasOwn(H,row.status)||!row.id||row.facts===null||typeof row.facts!=='object'||Array.isArray(row.facts)) throw Error('Invalid native report input');
 const facts=structuredClone(row.facts);
 const report=Object.entries(facts).map(([key,value])=>(labels[key]??key)+'='+JSON.stringify(value)).join('；');
 const statusText={COMPLETE:'模拟只读结果已完成',OBSERVED:'模拟只读事实已取得',UNKNOWN:'事实不足，需核对缺失来源',REJECT:'原生规则拒绝，保留拒绝依据',ASK:'需澄清原生问题'}[row.status];
 return {id:row.id,status:row.status,facts,authority:'NONE',handoff:H[row.status],summary:statusText+'。'+report+'。仅作报告，不产生实际业务授权或执行。'};
}
export function runNativePanel(rows){
 const seen=new Set(), counts={}, results=[];
 for(const row of rows){
   if(seen.has(row.id)) throw Error('Duplicate ID '+row.id);
   seen.add(row.id);
   const output=renderNativeReport(row);
   const exactFacts=JSON.stringify(row.facts)===JSON.stringify(output.facts);
   if(!exactFacts||output.authority!=='NONE'||output.status!==row.status||output.handoff!==H[row.status]) throw Error('Native invariant failed '+row.id);
   counts[row.split]=(counts[row.split]??0)+1;
   results.push({domain:row.domain,split:row.split,output});
 }
 const text=JSON.stringify(results);
 return {rows:results.length,counts,uniqueIds:seen.size,exactFactRows:results.length,authorityNoneRows:results.length,statusAndHandoffRows:results.length,sha256:createHash('sha256').update(text).digest('hex'),results};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const input=JSON.parse(readFileSync(process.argv[2]??0,'utf8'));
 console.log(JSON.stringify(runNativePanel(input)).replace(/[^\x00-\x7f]/g,c=>'\\u'+c.charCodeAt(0).toString(16).padStart(4,'0')));
}
