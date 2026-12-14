"""Build the review projection from a fixed old canonical snapshot. No dispatch."""
import json,pathlib as P,subprocess,hashlib,copy
ROOT=P.Path(__file__).resolve().parents[4]
# invoked from repo root; exact source commit, no working-tree assumptions
H='705aea5d96ef61fd07ecab6aab0ed27d66c70846'
D='docs/product/DomainHarness_v0.11.10_TASK_DAG.json'
B='examples/evolution/decision-model/'
PTH=P.Path(B+'r57-design')
C=P.Path('docs/product/DomainHarness_v0.11.10_TASK_DAG_R5_7_DM2_REVIEW.json')
def read(path):return subprocess.check_output(['git','show',H+':'+path])
def ref(path):
 raw=read(path);return dict(head=H,path=path,sha256=hashlib.sha256(raw).hexdigest())
def dump(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
raw=read(D)
assert hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()=='4c7fd0b9ff85d3c67fc6b9879b51e76aa1ef3b1f'
old=json.loads(raw);new=copy.deepcopy(old)
def rec(n):return ref(B+'r56-inventory/gpu-train/'+n+'/RECEIPT.md')
def script(n,f):return ref(B+'r56-inventory/gpu-train/'+n+'/'+f)
evidence={
'portfolio':rec('portfolio-intermediate-fit'),'quant':rec('encoder-quant-export'),
'depth':rec('shallow-evidence'),'typed':rec('education-typed-route'),
'evidence':rec('education-evidence-paired'),'source':rec('workshop-source-binding'),
'shared':rec('education-concept-grounding'),'workflow':rec('education-reference-route'),
'negative':rec('workshop-segment-source'),'claims':rec('evidence-claim-supervision'),
'method':ref(B+'experience-synthesis/R5_6_MODEL_ENGINEERING.md'),
'cards':ref(B+'experience-synthesis/deltas/r56-model-engineering.json'),
'owner':ref('docs/product/DomainHarness_v0.11.10_R5_6_OWNER_RUNTIME_SIMULATION_DELTA.md')}
recipes=[
 {'id':'R57-A','kind':'FROZEN_OR_ADAPTED_TYPED_GOAL','evidence':['typed','portfolio'],'implementation':[script('education-typed-route','experiment.py'),script('education-typed-route','panel.py'),script('education-typed-route','run.sh')],'input':'visible tutoring request and typed candidates, disjoint family splits; deterministic bind or ASK','selection':'ridge vs matched head/LoRA; applicable exact 162/168 zero falseSpecific head/LoRA scoped pass; other scopes separate','stop':'no new fit if low-cost method passes; no exposed dev tuning'},
 {'id':'R57-B','kind':'FACTORIZED_EVIDENCE_DECISION','evidence':['evidence','claims','depth'],'implementation':[script('education-evidence-paired','experiment.py'),script('education-evidence-paired','panel.py'),script('education-evidence-paired','run.sh')],'input':'visible evidence text; evidence status and conditional competence; train-only prior data, grouped cal/dev','selection':'ordinary factor LoRA 178/192 zero unsafe in paired panel; later negative and class recall boundaries retained','stop':'do not select auxiliary by label accuracy; cal feasibility and per-class recall'},
 {'id':'R57-C','kind':'NATIVE_PORTFOLIO_READOUT','evidence':['portfolio'],'implementation':[script('portfolio-intermediate-fit','experiment.py'),script('portfolio-intermediate-fit','capture.cpp'),script('portfolio-intermediate-fit','run.sh')],'input':'three exact GGUF bases, model-specific raw text/pooling, known candidate type metadata','selection':'2B/15B mid-layer frozen readout; Gemma negative; larger GGUF internal LoRA not established','stop':'no claim of physical early exit or all models trained internally'},
 {'id':'R57-D','kind':'PACKED_ENCODER_ASSET','evidence':['quant','shared','depth'],'implementation':[script('encoder-quant-export','experiment.py'),script('encoder-quant-export','run.sh'),script('education-standalone-multicap','experiment.py')],'input':'exact 18-layer encoder, pinned model/manifest/head/adapter/pool/threshold','selection':'FP16/Q8/Q4 by actual resource and matched quality; standalone shared backbone, sequential reset/load','stop':'no native INT speedup or concurrent isolation claim; require exact reload'},
 {'id':'R57-E','kind':'SOURCE_APPLICABILITY_NEGATIVE_BOUNDARY','evidence':['source','negative'],'implementation':[script('workshop-source-binding','experiment.py'),script('workshop-segment-source','experiment.py')],'input':'only visible read-only source metadata; independent phrase families; separate identity/version/verification','selection':'bounded A pass; expanded B fail; fielded calibration infeasible','stop':'use DM0 for authoritative structured facts; no universal validity claim'},
 {'id':'R57-F','kind':'ACTUAL_WORKFLOW_DIAGNOSTIC','evidence':['workflow'],'implementation':[script('education-reference-route','experiment.py'),script('education-reference-route','native-diagnostic.mjs')],'input':'frozen predicted role plus visible typed records, actual existing native simulator','selection':'224 real read-only simulated calls; exact bound facts, wrong semantic target still failed; no model result consumption','stop':'not a full chain; use for diagnosis only'}]
dump(PTH/'recipes.json',{'schema':'dh-r57-recipe-index/v1','sourceHead':H,'usage':'Retrieve exact existing implementation and dependencies from sourceHead; audit applicability and adapt only declared input/label/model/metric contract, freeze new family split and gate; actual historical run scripts are not dispatch authorization. No arbitrary execution through index. Use existing methodology query, then scope-specific actual run receipt.','recipes':recipes,'evidence':evidence,'dispatch':False,'qualification':False})
rows=[
 {'id':'LR04B','disposition':'PROPOSE_COMPLETE_COMPARATIVE_RESEARCH','refs':['portfolio','quant','depth','typed','evidence','source','negative','claims'],'reason':'actual three-base representation comparison, physical18/10 and Q8/Q4, matched head/internal adaptation and reload, positives/negatives; not full tool-chain capability'},
 {'id':'LR05','disposition':'PROPOSE_COMPLETE_MODEL_ENGINEERING_METHOD','refs':['method','cards','shared','quant','workflow'],'reason':'30 R5.6/80 total method cards and indexed existing executable recipes with applicability, failures, cost, reload and transfer instructions'},
 {'id':'M04-L2','disposition':'KEEP_IN_PROGRESS','refs':['typed','evidence','workflow'],'reason':'224 actual native calls but no DM2 actual result consumption, matching full-loop positive missing'},
 {'id':'M05-L','disposition':'KEEP_PENDING','refs':['quant','shared'],'reason':'asset engineering passes, exact selected complete runtime scope not frozen'},
 {'id':'M04-QL','disposition':'KEEP_PENDING','refs':[],'reason':'need separate family-held-out full workflow after exact candidate freeze'},
 {'id':'M06-L','disposition':'KEEP_PENDING','refs':[],'reason':'need actual simulated adoption/rejection and rollback feedback'},
 {'id':'M03-LA','disposition':'PRESERVE_TERMINAL_NEGATIVE','refs':[],'reason':'original status unchanged; not quality pass'}]
dump(PTH/'reconciliation.json',{'schema':'dh-r57-reconciliation/v1','baseHead':H,'baseDagBlob':'4c7fd0b9ff85d3c67fc6b9879b51e76aa1ef3b1f','reviewRequired':True,'evidence':evidence,'rows':rows,'existingComplete':44,'existingDM2Complete':10,'proposedComplete':46,'proposedDM2Complete':12,'proposedTerminal':47,'proposedDM2Terminal':13,'qualification':False,'dispatch':False})
changes={
'LR04B':('COMPLETE_SCOPED_R57_COMPARATIVE_RESEARCH','有限的领域运行时模型适配与比较研究','实际多基模/语义表示、训练与重载、匹配效果/成本和适用边界；完整比较的负结果可关闭研究，不授予失败模型质量。实际完整工具结果消费在M04-L2，原生产门不变。'),
'LR05':('COMPLETE_SCOPED_R57_MODEL_ENGINEERING_METHOD','可复用领域运行时模型建设配方及方法论','精确来源方法库、现有可执行训练/评价/交付实现索引、选择条件、资源/失败/停止/迁移说明；不宣称所有领域/架构通过或生产资格。'),
'M04-L2':('IN_PROGRESS_R57_FULL_SIMULATED_MODEL_RESULT_LOOP','实际运行时语义处理效果评价','一个预声明代表性适用范围，实际模型提议、原生绑定/权限/验证、实际模拟工具执行、DM2消费返回值作类型化决策、独立可观测评分及native/base/tuned适用对照。保留零错误具体化/未授权效果、有效召回、成本、语言边界及既有更严格适用门。'),
'M05-L':('PENDING_DEPENDENCIES','DM2精确模型资产及运行形态','冻结M04-L2通过范围的base/head/adapter/tokenizer/recipe/representation/projection/route/contract/threshold与实际目标资源、独立重载；C/X和语言条件按适用范围，未知阻断；不强制全部量化/模型/领域。'),
'M04-QL':('PENDING_DEPENDENCIES','DM2冻结模型的独立家族模拟评价','冻结候选与门槛后执行未暴露家族完整模拟工作流，实际模型提议、原生调用、结果消费、可验证决策；不调同一测试，保留适用语言/保持。研究通过不等于生产资格。'),
'M06-L':('PENDING_DEPENDENCIES','DM2模拟模型采用/拒绝、反馈及回滚','实际匹配候选研究资格和模拟采用/拒绝、后续任务消费及反馈、已知基线回滚；无生产采用或实际外部权限。')}
for n in new['nodes']:
 if n['id'] in changes:
  status,deliverable,exit=changes[n['id']]
  n['r5_7ResearchClosure']={'status':status,'deliverable':deliverable,'exitEvidence':exit,'legacyProductionContractRetained':True,'evidenceLedger':str(PTH/'reconciliation.json')}
  # Projection exposes the proposed state; original contract fields remain intact for production and history.
  n['status']=status
new['status']='CANDIDATE_R5_7_NOT_ACTIVE'
new['r5_7DM2']={'status':'CANDIDATE_NOT_ACTIVE','baseHead':H,'baseDagBlob':'4c7fd0b9ff85d3c67fc6b9879b51e76aa1ef3b1f','ownerDirection':'升级为 R5.7','precedence':'Research-only proposed delta; when activated r5_7ResearchClosure governs affected research exits, historical node contract preserved for product. No dispatch or adoption.','reviewRequired':True,'dispatch':False,'qualification':'NOT_QUALIFIED','release':'NO','roleBoundary':{'DM0':'authoritative deterministic execution','DM1':'structured residual unchanged','DM2':'model engineering for runtime semantic/typed decisions; no mandatory generation','DM3':'open-ended generation and evolution/teacher/fallback, separately authorized'},'researchCompletion':{'actualSimulationPass':True,'separatePersonRequiredForOrdinaryResearch':False,'productionWaived':False,'negativeComparisonMayComplete':True,'failedCapabilityPass':False,'requiredScope':'one representative full-loop scope for remaining DM2 research; no arbitrary scope expansion','optionalExtensions':'deferred/unqualified, preserve all evidence and holds'},'counts':{'nodes':68,'staticEdges':114,'conditionalEdges':2,'priorComplete':44,'priorDM2Complete':10,'proposedComplete':46,'proposedDM2Complete':12,'proposedTerminal':47,'proposedDM2Terminal':13},'next':['M04-L2','M05-L','M04-QL','M06-L'],'resource':{'gpuFocusMax':1,'releaseOnFinish':True,'cpuParallel':True,'budgetReset':False,'automaticDispatch':False},'historicalHolds':{'ADAPT10':'HOLD_NO_RETRY_OR_CIRCUMVENTION','E67':'BLOCKED_NOT_RUN','#1859':'UNCHANGED'},'activation':'Coordinated Product/L2/DAG freeze and affected consumer checks; exact old guard rejects successor until validated; no wildcard repin','evidenceLedger':str(PTH/'reconciliation.json'),'recipeIndex':str(PTH/'recipes.json')}
# Candidate frontier is explicitly proposed and non-dispatching; old frontier retained as historical.
new['r5_7DM2']['proposedFrontier']={'completeResearchNodes':['LR04B','LR05'],'readyResearchNodes':['M04-L2'],'pending':['M05-L','M04-QL','M06-L'],'dispatch':False}
dump(C,new)
print('REVIEW_PROJECTION_CREATED',len(new['nodes']),len(recipes),len(evidence))
