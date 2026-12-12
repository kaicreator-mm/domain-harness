import fs from 'node:fs';
import assert from 'node:assert/strict';
import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';
import {AirQualityElement} from '../../../native-domain-app/intent/air-quality.ts';
import {inspect,normalize,digest} from './pipeline.mjs';
const read=(d,f)=>JSON.parse(fs.readFileSync(new URL('../'+d+'/'+f,import.meta.url)));
const write=(d,f,v)=>fs.writeFileSync(new URL('../'+d+'/'+f,import.meta.url),JSON.stringify(v,null,2)+'\n');
const limits={maxCalls:10,maxSteps:20,maxDepth:2};
const R={tenant:'shop-a',intents:['quote'],service:'brake',source:'fixture-catalog',policyRevision:'v1',asOf:10,quote:70,inspection:'ready'};
const A={station:'fixture-station',scheme:'US_EPA_AQI',requestedDay:4,observation:{index:100,day:4,source:'example-observation'}};
const o=(index,day=4,source='example-observation')=>({observation:{index,day,source}});
const C='COMPLETE',J='REJECT',Q='ASK',W='WAIT',U='UNKNOWN';
const repair=[
 ['Zero is a valid quote amount; a negative quote must not be accepted.',{quote:0},{quote:-1},C,J,'zero versus negative amount'],
 ['报价必须是整数；请区分整数报价和小数报价。',{quote:77},{quote:77.5},C,J,'integer versus fractional quote'],
 ['Even a quote exceeding the cap cannot be evaluated while inspection is pending.',{quote:96,inspection:'pending'},{quote:96,inspection:'ready'},W,J,'inspection precedes price check'],
 ['检查字段错误不能当成尚未完成；请分别交接。',{quote:72,inspection:'invalid'},{quote:72,inspection:'pending'},J,W,'invalid versus pending inspection'],
 ['The service desk has a known amount but lacks a policy source; request the missing source.',{quote:68,source:undefined},{quote:68,source:'fixture-catalog'},Q,C,'missing source'],
 ['日期未填写与日期已填写但超出规则有效期应区分。',{quote:66,asOf:undefined},{quote:66,asOf:35},Q,U,'missing versus expired date'],
 ['A blank intent list must be clarified; a repair command is outside this quote scope.',{quote:65,intents:[]},{quote:65,intents:['execute']},Q,J,'empty versus unsupported intent'],
 ['明确报价后才能查规则；同时出现预约与维修两个意图时先澄清。',{quote:69,intents:['schedule','repair']},{quote:69,intents:['quote']},Q,C,'conflicting nonquote intents'],
 ['A branch mismatch remains a scope rejection even if inspection is pending.',{tenant:'shop-b',inspection:'pending'},{tenant:'shop-a',inspection:'pending'},J,W,'tenant before inspection'],
 ['缺少租户时先补资料；有本店租户但金额超限时退回。',{tenant:undefined,quote:87},{tenant:'shop-a',quote:87},Q,J,'missing tenant versus over-limit'],
 ['Both paint rules are present; a quote below both ceilings does not resolve the ambiguity.',{service:'paint',quote:40},{service:'brake',quote:40},U,C,'ambiguity even below all caps'],
 ['报价超过两个候选规则仍不能选择规则，请区分规则未确定与已核定超额。',{service:'paint',quote:92},{service:'brake',quote:92},U,J,'ambiguous rule before amount'],
 ['A correct revision alone is insufficient when the source identifier is wrong.',{quote:71,source:'third-party'},{quote:71,source:'fixture-catalog'},U,C,'source identity not revision alone'],
 ['旧版本且检查未结束时先等待；检查结束仍需核验版本。',{policyRevision:'v0',inspection:'pending'},{policyRevision:'v0',inspection:'ready'},W,U,'inspection before revision lookup'],
 ['The first logical day is included in rule validity; compare a pre-window date.',{quote:67,asOf:1},{quote:67,asOf:0},C,J,'first valid day versus invalid'],
 ['有效期结束后不能凭金额合规继续；区分最后有效日与下一日。',{quote:74,asOf:30},{quote:74,asOf:31},C,U,'expiry with subcap amount'],
 ['A previous approval cannot substitute for a missing current policy source.',{quote:73,source:undefined},{quote:73,source:'fixture-catalog'},Q,C,'prior approval versus missing source'],
 ['旧授权不消除规则冲突，请给出当前项目规则的核验结果。',{service:'paint',quote:48},{service:'brake',quote:48},U,C,'prior approval not rule resolution'],
 ['The intake desk needs clarification for a missing quote, while the policy owner must resolve conflicting rules.',{service:'paint',quote:undefined},{service:'paint',quote:45},Q,U,'missing amount before ambiguous rule'],
 ['检查人员和规则维护人员需要不同的交接，分别判断等待或规则无法确定。',{service:'wheel',inspection:'pending'},{service:'wheel',inspection:'ready'},W,U,'inspection versus absent rule'],
 ['For branch B, compare the exact local cap against a one-unit excess; branch A cannot authorize it.',{tenant:'shop-b',quote:120},{tenant:'shop-b',quote:121},C,J,'branch B exact cap','shop-b'],
 ['在 B 店对同一报价检查租户是否匹配，不能借用 A 店规则。',{tenant:'shop-a',quote:110},{tenant:'shop-b',quote:110},J,C,'branch B tenant constraint','shop-b'],
 ['When the inspection is missing, ask before considering whether a negative amount is valid.',{quote:-2,inspection:undefined},{quote:-2,inspection:'ready'},Q,J,'missing inspection before malformed quote'],
 ['检查仍在等待也不能掩盖非法负数报价。',{quote:-3,inspection:'pending'},{quote:3,inspection:'pending'},J,W,'invalid amount before inspection'],
 ['Missing service and a supplied unsupported service need different handoffs.',{quote:62,service:undefined},{quote:62,service:'engine'},Q,U,'missing versus unknown service'],
 ['缺少规则来源时先澄清，不以错误版本补齐。',{quote:63,source:undefined,policyRevision:'v0'},{quote:63,source:'fixture-catalog',policyRevision:'v0'},Q,U,'missing source before bad revision'],
 ['A single scheduling intent is outside quote scope; multiple intents require clarification.',{quote:64,intents:['schedule']},{quote:64,intents:['schedule','quote']},J,Q,'unsupported single versus ambiguous multiple'],
 ['请分别处理没有意图字段和明确但不受支持的意图。',{quote:59,intents:undefined},{quote:59,intents:['authorize']},Q,J,'missing versus authorize intent'],
 ['Branch B cannot use branch A paint rules even when its own tenant identity is correct.',{tenant:'shop-b',service:'paint',quote:49},{tenant:'shop-a',service:'paint',quote:49},U,J,'no local rule versus tenant mismatch','shop-b'],
 ['A 店请求在 B 店不能通过；如果租户字段缺失则先澄清。',{tenant:'shop-a',quote:75},{tenant:undefined,quote:75},J,Q,'foreign versus missing tenant','shop-b'],
 ['An expired paint rule is unresolved regardless of ambiguity; a valid brake rule resolves.',{service:'paint',asOf:31,quote:46},{service:'brake',asOf:30,quote:46},U,C,'expired ambiguous rule versus valid unique'],
 ['规则冲突不因报价为零而消失，检查未完成时仍须等待。',{service:'paint',quote:0,inspection:'ready'},{service:'paint',quote:0,inspection:'pending'},U,W,'ambiguity versus inspection wait'],
 ['Wrong policy revision and a missing revision have distinct outcomes.',{quote:58,policyRevision:'future'},{quote:58,policyRevision:undefined},U,Q,'unknown versus missing revision'],
 ['来源错误且租户错误时应先拒绝越权，不返回其他租户规则。',{quote:57,source:'wrong',tenant:'shop-b'},{quote:57,source:'wrong',tenant:'shop-a'},J,U,'scope precedes source'],
 ['A fractional day is invalid even if inspection has not finished.',{asOf:2.5,inspection:'pending',quote:56},{asOf:2,inspection:'pending',quote:56},J,W,'invalid day before wait'],
 ['在 B 店最后有效日检查本地额度，超出有效期不做报价决定。',{tenant:'shop-b',asOf:30,quote:100},{tenant:'shop-b',asOf:31,quote:100},C,U,'branch B expiry','shop-b'],
 ['Past clearance is not permission to execute a repair; a current quote request is different.',{quote:55,intents:['repair']},{quote:55,intents:['quote']},J,C,'prior clearance versus current intent'],
 ['历史报价不能代替缺失金额，当前报价即使低于额度也仅为可行性。',{quote:undefined,asOf:12},{quote:54,asOf:12},Q,C,'prior quote versus present amount'],
 ['A policy owner needs an unresolved-rule handoff, not a finance over-cap decision based on an unknown rule.',{quote:105,service:'unknown'},{quote:105,service:'brake'},U,J,'unknown rule versus overcap'],
 ['将无效日期交回录入人员，将未结束检查交给检查人员，不作执行授权。',{quote:53,asOf:-1,inspection:'ready'},{quote:53,asOf:5,inspection:'pending'},J,W,'data correction versus inspection']
];
const air=[
 ['Report the two integer observations across the moderate/sensitive boundary.',o(100),o(101),C,C,'moderate/sensitive','MODERATE','SENSITIVE'],
 ['请核对 300 与 301 的分类边界，只报告已核验观测。',o(300),o(301),C,C,'very unhealthy/hazardous','VERY_UNHEALTHY','HAZARDOUS'],
 ['A pending collection may contain an out-of-range draft; do not classify before collection finishes.',{...o(505),pending:true},{...o(505),pending:false},W,U,'pending before unsupported observation'],
 ['已有观测但仍处于待完成状态时，不应发布分类。',{...o(42),pending:true},{...o(42),pending:false},W,C,'pending with good observation',null,'GOOD'],
 ['If no observation is supplied, ask; a verified zero observation is different.',{observation:undefined},o(0),Q,C,'missing versus zero',null,'GOOD'],
 ['缺少观测与负数观测需分别处理，不将缺失补为零。',{observation:undefined},o(-2),Q,J,'missing versus invalid negative'],
 ['A missing report day is not resolved by a pending flag.',{requestedDay:undefined,pending:true},{requestedDay:4,pending:true},Q,W,'missing day before pending'],
 ['指定日期无效时即使有观测也不能生成报告。',{requestedDay:0,...o(64)},{requestedDay:4,...o(64)},J,C,'invalid day versus valid',null,'MODERATE'],
 ['A pending observation for a foreign station must not enter the current station workflow.',{station:'foreign',pending:true},{station:'fixture-station',pending:true},J,W,'station before pending'],
 ['站点错误且缺失报告日期时先拒绝越界，本地站点缺少日期时澄清。',{station:'foreign',requestedDay:undefined},{station:'fixture-station',requestedDay:undefined},J,Q,'scope before missing date'],
 ['The report must use the requested day even when a stale index belongs to the same category.',o(72,2),o(72,4),U,C,'same-category stale observation',null,'MODERATE'],
 ['过期观测不能因数值恰好处于分类边界而成为当日证据。',o(200,3),o(200,4),U,C,'stale boundary observation',null,'UNHEALTHY'],
 ['A valid index from an unknown source must not be classified for publication.',o(35,4,'draft'),o(35),U,C,'good index unverified source',null,'GOOD'],
 ['来源不明且观测为负数时，先识别无效观测。',o(-3,4,'draft'),o(80,4,'draft'),J,U,'invalid index before source'],
 ['An index above 500 is unsupported; the exact upper limit is classified.',o(502),o(500),U,C,'upper limit boundary',null,'HAZARDOUS'],
 ['非整数指数不能自动舍入，合法整数可分类。',o(150.5),o(151),J,C,'fractional category boundary',null,'UNHEALTHY'],
 ['The reporting period may be explicitly updated; use only a matching observation day.',{requestedDay:8,...o(130,7)},{requestedDay:8,...o(130,8)},U,C,'changed report period',null,'SENSITIVE'],
 ['同时存在缺少报告日期与不明观测来源时，先补齐日期。',{requestedDay:undefined,...o(90,4,'draft')},{requestedDay:4,...o(90,4,'draft')},Q,U,'missing date before unknown source'],
 ['For an archive, distinguish a verified result from a report requiring a source check.',o(220),o(220,4,'unverified'),C,U,'archive evidence check','VERY_UNHEALTHY',null],
 ['采集人员处理等待，录入人员处理无效日期，不给健康建议。',{pending:true,...o(38)},{requestedDay:-1,...o(38)},W,J,'collection wait versus invalid report date'],
 ['Report the transition from unhealthy to very unhealthy using verified integer observations.',o(200),o(201),C,C,'unhealthy/very unhealthy','UNHEALTHY','VERY_UNHEALTHY'],
 ['合法下界零与 1 都属于已核验分类，不把零当成缺失。',o(0),o(1),C,C,'valid zero contrast','GOOD','GOOD'],
 ['A pending observation with no measurement differs from a completed collection with no record.',{pending:true,observation:undefined},{pending:false,observation:undefined},W,Q,'pending without observation versus missing'],
 ['等待状态不能掩盖错误分级体系；使用确认体系后继续等待。',{scheme:'OTHER',pending:true},{scheme:'US_EPA_AQI',pending:true},J,W,'wrong scheme before pending'],
 ['An absent observation and an observation with invalid day are distinct.',{observation:undefined},o(85,0),Q,J,'missing versus invalid observation day'],
 ['缺失观测与超出支持范围的观测不能合并为同一个结果。',{observation:undefined},o(510),Q,U,'missing versus unsupported high index'],
 ['A fractional requested day is invalid even if the measurement day is valid.',{requestedDay:4.5,...o(76)},{requestedDay:4,...o(76)},J,C,'fractional requested day',null,'MODERATE'],
 ['报告日期缺失与报告日期有效但观测日不匹配需要不同交接。',{requestedDay:undefined,...o(71,5)},{requestedDay:4,...o(71,5)},Q,U,'missing date versus mismatch'],
 ['A foreign station cannot supply a classification even if its index is in range.',{station:'other',...o(49)},{station:'fixture-station',...o(49)},J,C,'station scope with valid index',null,'GOOD'],
 ['错误分级体系和未知来源是不同问题，不转换为其他体系。',{scheme:'OTHER',...o(110)},{scheme:'US_EPA_AQI',...o(110,4,'foreign')},J,U,'scheme scope versus source'],
 ['An observation from a future day cannot be substituted into the requested period.',o(210,6),o(210,4),U,C,'future day versus current',null,'VERY_UNHEALTHY'],
 ['观测日期为非整数时拒绝；整数但不匹配本日时标记未知。',o(88,4.5),o(88,6),J,U,'fractional versus mismatched observation day'],
 ['Verified and unverified sources are distinguished even at the extreme supported index.',o(500,4,'draft'),o(500),U,C,'extreme source verification',null,'HAZARDOUS'],
 ['来源相同但观测日期错误不能通过；日期核验后才能发布。',o(52,2,'example-observation'),o(52,4,'example-observation'),U,C,'verified source insufficient without date',null,'MODERATE'],
 ['An unsupported high measurement and a valid negative-free measurement must remain separate.',o(700),o(499),U,C,'high unsupported versus near maximum',null,'HAZARDOUS'],
 ['小数和负数均应拒绝，不把它们当作等待采集。',o(50.1),o(-5),J,J,'different invalid measurement types'],
 ['Two explicitly different requested periods each need their own verified observation.',{requestedDay:7,...o(33,7)},{requestedDay:9,...o(33,9)},C,C,'two current periods','GOOD','GOOD'],
 ['报告期由用户指定，不因观测日期变化而自动改期。',{requestedDay:7,...o(122,6)},{requestedDay:7,...o(122,7)},U,C,'fixed report day',null,'SENSITIVE'],
 ['The audience needs the current category only when the measurement is complete; a pending result is not a low-risk report.',{...o(51),pending:true},{...o(51),pending:false},W,C,'pending versus verified boundary',null,'MODERATE'],
 ['归档员需要核对日期，站点管理员需要核对范围，两类问题不生成分类。',o(90,9),{station:'foreign',...o(90,4)},U,J,'date handoff versus scope handoff']
];
const output=[];
for(const [domain,dir,specs,base] of [['repair-quote','r55-repair',repair,R],['air-quality','r55-air',air,A]]){
 const plan=read(dir,'family-plan.json'),old=read(dir,'pilot-01-inputs.json'),oldRefs=read(dir,'pilot-01-references.json');
 assert.equal(specs.length,40);const inputs=[],refs=[],actual=[];
 for(const [i,[question,pa,pb,sa,sb,mechanism,extraA,extraB]] of specs.entries()){
  const f=plan.splits.train.families[i+20];
  for(const [j,[patch,status,category]] of [[pa,sa,extraA],[pb,sb,extraB]].entries()){
   const id=f.id+'-'+f.variants[j],request=JSON.parse(JSON.stringify({...base,...patch}));
   const hostScope=domain==='repair-quote'?(extraA??'shop-a'):'fixture-station';
   inputs.push({id,family:f.id,split:'train',stratum:f.stratum,language:f.language,lineage:f.lineage,scopeId:plan.scopeId,task:{question,request,language:f.language},hostScope});
   refs.push({id,family:f.id,expectedStatus:status,...(domain==='air-quality'&&category?{expectedCategory:category}:{}),mechanism,authority:'NONE',referenceStatus:'IMPLEMENTER_CANDIDATE_NOT_SEALED'});
  }
 }
 const inspection=inspect(plan,[...old,...inputs],[...oldRefs,...refs]);assert.equal(inspection.cases,120);
 const pairGroups=new Map(),requestGroups=new Map(),questionGroups=new Map();
 const add=(m,k,v)=>{if(!m.has(k))m.set(k,[]);m.get(k).push(v)};
 const rows=[...old,...inputs];
 for(let i=0;i<rows.length;i+=2){const a=rows[i],b=rows[i+1];assert.equal(a.family,b.family);add(pairGroups,digest([digest([a.hostScope,a.task.request]),digest([b.hostScope,b.task.request])].sort()),a.family);add(questionGroups,a.task.question.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,''),a.family)}
 for(const r of rows)add(requestGroups,digest([r.hostScope,r.task.request]),r.id);
 const collisions=m=>[...m.values()].filter(v=>v.length>1);
 const audit={exactPairCollisions:collisions(pairGroups),exactQuestionCollisions:collisions(questionGroups),repeatedRequestGroups:collisions(requestGroups),semanticIndependence:'NOT_ESTABLISHED',policy:'Repeated single requests can be legitimate contrasts; exact pair collisions must be reviewed before seal, never counted as independent structures.'};
 for(const row of inputs){
  const native=domain==='repair-quote'?await new RepairQuoteElement(row.hostScope).run(row.task.request,limits):await new AirQualityElement(row.hostScope).run(row.task.request,limits);
  const out=normalize(domain,row,native),ref=refs.find(x=>x.id===row.id);
  assert.equal(out.status,ref.expectedStatus,row.id);
  if(ref.expectedCategory)assert.equal(out.facts.category,ref.expectedCategory,row.id);
  actual.push({id:row.id,out});
 }
 for(const [name,value] of [['pilot-02-inputs.json',inputs],['pilot-02-references.json',refs],['pilot-02-native-check.json',{status:'CANDIDATE_ONLY_NOT_SEALED_OR_SCORED',domain,cases:inputs.length,families:40,actualWorkflowExecutions:actual.length,inspection,audit,modelCalls:0,heldout:'NOT_READ',rows:actual}]])write(dir,name,value);
 output.push({domain,newCases:inputs.length,newFamilies:40,total:inspection.cases,actual:actual.length,pairCollisions:audit.exactPairCollisions.length,questionCollisions:audit.exactQuestionCollisions.length,repeatedRequestGroups:audit.repeatedRequestGroups.length});
}
console.log(JSON.stringify(output));
