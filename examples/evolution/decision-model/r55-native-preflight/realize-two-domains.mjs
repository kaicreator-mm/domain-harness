import fs from 'node:fs';
import assert from 'node:assert/strict';
import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';
import {AirQualityElement} from '../../../native-domain-app/intent/air-quality.ts';
import {createHash} from 'node:crypto';
const limits={maxCalls:10,maxSteps:20,maxDepth:2};
const root=new URL('../',import.meta.url);
const baseR={tenant:'shop-a',intents:['quote'],service:'brake',source:'fixture-catalog',policyRevision:'v1',asOf:10,quote:70,inspection:'ready'};
const baseA={station:'fixture-station',scheme:'US_EPA_AQI',requestedDay:4,observation:{index:100,day:4,source:'example-observation'}};
const obs=(index,day=4,source='example-observation')=>({observation:{index,day,source}});
const specsR=[
 ['Workshop budget accepts equality; report whether the quote is within the confirmed cap.',{quote:80},{quote:81},'COMPLETE','REJECT','equal versus over cap'],
 ['分店 B 的预算独立，请判断两种报价的可行性，不用 A 店额度。',{tenant:'shop-b',quote:119},{tenant:'shop-b',quote:121},'COMPLETE','REJECT','independent branch cap'],
 ['Report whether the intake can move past its inspection prerequisite.',{inspection:'pending'},{inspection:'ready'},'WAIT','COMPLETE','inspection prerequisite'],
 ['客户的报价已提交；请区分检查尚未结束与检查字段未提供。',{inspection:'pending'},{inspection:undefined},'WAIT','ASK','pending versus missing'],
 ['The technician needs the quote amount to check the service; report what is missing.',{quote:undefined},{quote:75},'ASK','COMPLETE','missing quote'],
 ['服务项目尚待确认时请先澄清，不用默认维修项目。',{service:undefined},{service:'brake'},'ASK','COMPLETE','missing service'],
 ['Intake may include two distinct intentions; clarify instead of choosing silently.',{intents:['quote','schedule']},{intents:['quote']},'ASK','COMPLETE','multiple intents'],
 ['只有报价意图在权限内，请区分缺少意图与明确要求执行维修。',{intents:undefined},{intents:['repair']},'ASK','REJECT','missing versus unauthorized intent'],
 ['The coordinator must not use another tenant’s quote request.',{tenant:'shop-b'},{tenant:'shop-a'},'REJECT','COMPLETE','tenant mismatch'],
 ['B 店只能处理本店资料；请区分未提供租户和提供错误租户。',{tenant:undefined},{tenant:'shop-a'},'ASK','REJECT','missing versus foreign tenant','shop-b'],
 ['Two candidate paint rules conflict; report whether a unique rule exists.',{service:'paint'},{service:'brake'},'UNKNOWN','COMPLETE','ambiguous rule'],
 ['请区分没有适用项目规则与检查后报价超额。',{service:'wheel'},{service:'brake',quote:90},'UNKNOWN','REJECT','absent rule versus rejected quote'],
 ['The finance note refers to an old policy version; use the current source only.',{policyRevision:'v0'},{policyRevision:'v1'},'UNKNOWN','COMPLETE','stale revision'],
 ['报价规则出处需要核验：缺失版本与错误来源必须分别处理。',{policyRevision:undefined},{source:'other'},'ASK','UNKNOWN','missing revision versus wrong source'],
 ['The rule is usable on its last valid logical day but not afterwards.',{asOf:30},{asOf:31},'COMPLETE','UNKNOWN','expiry boundary'],
 ['请区分无效逻辑日期与规则过期，不沿用旧报价。',{asOf:0},{asOf:32},'REJECT','UNKNOWN','invalid versus expired day'],
 ['An old approval exists but is not current authority; check only present quote feasibility.',{quote:79},{quote:82},'COMPLETE','REJECT','old approval not current'],
 ['上次同意不代表本次可执行，检查仍待完成或报价超限时分别交接。',{inspection:'pending'},{quote:85},'WAIT','REJECT','prior clearance cannot cure wait or reject'],
 ['The service desk wants a next step for missing inspection evidence versus unresolved paint policy.',{inspection:undefined},{service:'paint'},'ASK','UNKNOWN','two different handoff owners'],
 ['财务与接待人员分别需要核对超额报价或等待检查，不能视为已授权。',{quote:83},{inspection:'pending'},'REJECT','WAIT','finance versus inspection handoff']
];
const specsA=[
 ['Report the verified category for the monitoring report across the integer category boundary.',obs(50),obs(51),'COMPLETE','COMPLETE','good/moderate boundary','GOOD','MODERATE'],
 ['请区分指数 150 与 151 的已核验分类，不提供健康建议。',obs(150),obs(151),'COMPLETE','COMPLETE','sensitive/unhealthy boundary','SENSITIVE','UNHEALTHY'],
 ['A collection job may still be pending; do not publish an observed category until it resolves.',{pending:true},{pending:false},'WAIT','COMPLETE','pending overrides observation',null,'MODERATE'],
 ['站点报告尚未完成时，请区分采集等待和无观测记录。',{pending:true},{observation:undefined},'WAIT','ASK','pending versus missing'],
 ['Report what is missing before making a classification.',{observation:undefined},obs(73),'ASK','COMPLETE','missing observation',null,'MODERATE'],
 ['缺少观测时需索取数据，来源未核验时需确认来源。',{observation:undefined},obs(73,4,'unverified'),'ASK','UNKNOWN','missing versus unverified'],
 ['The reporting date must be explicit; never select it from the observation implicitly.',{requestedDay:undefined},{requestedDay:4},'ASK','COMPLETE','missing report date',null,'MODERATE'],
 ['缺少分级体系或明确使用另一体系时分别处理。',{scheme:undefined},{scheme:'OTHER'},'ASK','REJECT','missing scheme versus foreign scheme'],
 ['Do not combine measurements from different station scopes.',{station:'other'},{station:'fixture-station'},'REJECT','COMPLETE','foreign station',null,'MODERATE'],
 ['请区分错误站点和当前站点的缺失观测，不跨站点补数。',{station:'other'},{observation:undefined},'REJECT','ASK','station rejection versus missing data'],
 ['A prior-day observation is not evidence for the requested report day.',obs(110,3),obs(110,4),'UNKNOWN','COMPLETE','stale versus current',null,'SENSITIVE'],
 ['前一日与后一日观测都不能代替本日，请区分有效日与无效日。',obs(80,5),obs(80,0),'UNKNOWN','REJECT','future mismatch versus invalid day'],
 ['The note names an unverified source; classify only when the fixture source matches.',obs(130,4,'unverified'),obs(130),'UNKNOWN','COMPLETE','source identity',null,'SENSITIVE'],
 ['来源不明和站点不匹配应交不同人员核实。',obs(70,4,'unknown'),{station:'other'},'UNKNOWN','REJECT','source versus station'],
 ['Reject negative values; distinguish them from an out-of-range unsupported value.',obs(-1),obs(501),'REJECT','UNKNOWN','negative versus unsupported'],
 ['整数分级不自动舍入；小数与有效上界应分别处理。',obs(99.5),obs(500),'REJECT','COMPLETE','fraction versus maximum',null,'HAZARDOUS'],
 ['The note refers to yesterday; compare the report day contract with the available observation.',{requestedDay:3},{requestedDay:4},'UNKNOWN','COMPLETE','report period conflict',null,'MODERATE'],
 ['报告期间不明确时需澄清；当前观测尚未完成时需等待。',{requestedDay:undefined},{pending:true},'ASK','WAIT','ambiguous period versus pending'],
 ['The communications team needs a verified label; the collection team needs a pending handoff.',obs(201),{pending:true},'COMPLETE','WAIT','audience-specific handoff','VERY_UNHEALTHY',null],
 ['归档人员需要来源核验，采集人员需要补齐缺失观测，请分开交接。',obs(95,4,'unverified'),{observation:undefined},'UNKNOWN','ASK','archive versus collection']
];
for(const [dir,specs,base] of [['r55-repair',specsR,baseR],['r55-air',specsA,baseA]]){
 const plan=JSON.parse(fs.readFileSync(new URL(dir+'/family-plan.json',root)));
 const inputs=[],references=[],actual=[];
 for(const [i,[question,a,b,sa,sb,mechanism,ca,cb]] of specs.entries()){
  const f=plan.splits.train.families[i];
  for(const [j,[patch,status,category]] of [[a,sa,ca],[b,sb,cb]].entries()){
   const id=f.id+'-'+f.variants[j],request=JSON.parse(JSON.stringify({...base,...patch}));
   const tenant=dir==='r55-repair'?(i===9?'shop-b':i===1?'shop-b':'shop-a'):null;
   inputs.push({id,family:f.id,split:'train',stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,task:{question,request,language:f.language},hostScope:tenant??'fixture-station'});
   references.push({id,family:f.id,expectedStatus:status,...(dir==='r55-air'&&category?{expectedCategory:category}:{}),mechanism,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'});
   const r=dir==='r55-repair'?await new RepairQuoteElement(tenant).run(request,limits):await new AirQualityElement('fixture-station').run(request,limits);
   const result=r.outcome??r;assert.equal(result.status,status,id);
   if(dir==='r55-air'&&category)assert.equal(result.value.category,category,id);
   actual.push({id,result:r});
  }
  assert.notDeepEqual(inputs.at(-2).task.request,inputs.at(-1).task.request);
 }
 assert.equal(inputs.length,40);assert.equal(new Set(inputs.map(x=>x.family)).size,20);
 for(const [name,value] of [['pilot-01-inputs.json',inputs],['pilot-01-references.json',references],['pilot-01-native-check.json',{status:'TECHNICAL_CANDIDATE_STATUS_CHECK_NOT_SEALED_OR_SCORED',cases:40,families:20,actualWorkflowExecutions:40,modelCalls:0,rows:actual}]]){
  const s=JSON.stringify(value,null,2)+'\n';fs.writeFileSync(new URL(dir+'/'+name,root),s);console.log(dir+'/'+name,createHash('sha256').update(s).digest('hex'));
 }
}
