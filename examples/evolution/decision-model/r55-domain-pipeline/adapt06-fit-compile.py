"""New author-defined synthetic technical fit only; exclude every previously scored coordinate."""
import pathlib,json,hashlib,importlib.util,collections,copy
H=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((H/n).read_bytes())
spec=importlib.util.spec_from_file_location('contract',H/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
reg=c.registry()
proto=next(r['request'] for r in read('adapt05-atomic-inputs.json')['rows'] if r['kind']=='atomic')
anchor=json.loads(proto['messages'][1]['content'])['task']
# Each row is independently specified by construction. Paired language forms are explicit.
patterns={
'MANDATORY:A':[
 [('The signed review sheet makes A a prerequisite','签署的评估表将 A 规定为先决条件'),('The signed review sheet says dropping A is permissible','签署的评估表允许放弃 A'),('The signed review sheet has an unresolved entry about whether A is necessary','签署的评估表关于 A 是否必要的条目尚未确定'),('The signed review sheet records the edition of A','签署的评估表记录了 A 的版本')],
 [('The screening rule requires retaining A in every admissible selection','筛选规则要求所有合规选项保留 A'),('The screening rule accepts selections that leave out A','筛选规则接受不包含 A 的选项'),('The screening rule is incomplete on whether leaving out A is acceptable','筛选规则尚未明确能否不包含 A'),('The screening rule refers to the identifier A','筛选规则提到标识符 A')],
 [('The final comparison is valid only if A is included','最终比较只有包含 A 才有效'),('The final comparison remains valid if A is excluded','最终比较即使排除 A 也有效'),('The validity of a comparison excluding A has not been determined','排除 A 的比较是否有效尚未确定'),('The final comparison displays the name of A','最终比较显示 A 的名称')]],
'MANDATORY:B':[
 [('The approved checklist makes selection of B compulsory','已批准清单规定必须选取 B'),('The approved checklist permits leaving B unselected','已批准清单允许不选 B'),('The approved checklist leaves the selection requirement for B pending','已批准清单关于 B 的选取要求仍待确定'),('The approved checklist contains the ISBN of B','已批准清单包含 B 的书号')],
 [('Without B the selection does not satisfy the current review criterion','缺少 B 的选取不符合当前评估条件'),('A selection without B satisfies the current criterion as far as B is concerned','就 B 而言，不含 B 的选取符合当前条件'),('Whether a selection without B satisfies the criterion is unresolved','不含 B 的选取是否符合条件尚无定论'),('The current criterion names the second item B','当前条件称第二个项目为 B')],
 [('The panel insists that B be kept in the report','评审组坚持报告必须保留 B'),('The panel explicitly makes keeping B voluntary','评审组明确保留 B 属自愿'),('The panel is divided on whether keeping B should be required','评审组对是否必须保留 B 尚有分歧'),('The panel has read the title of B','评审组已阅读 B 的书名')]],
'NO_TRANSFER_BETWEEN_PREVIEWS':[
 [('The binding finance clause forbids using the balance of either preview for its counterpart','具有约束力的财务条款禁止将任一预览的余额用于另一项'),('The binding finance clause permits using the balance of either preview for its counterpart','具有约束力的财务条款允许将任一预览的余额用于另一项'),('The finance clause on whether one balance may fund the other is not settled','财务条款尚未确定一项余额能否用于另一项'),('The finance sheet records the balance of both previews','财务表记录了两项预览的余额')],
 [('The approved funding rule keeps each preview budget nontransferable','已批准资金规则规定每项预览预算不可调拨'),('The approved funding rule makes the two preview budgets transferable between them','已批准资金规则允许两项预览预算互相调拨'),('The funding rule has an unresolved transferability provision','资金规则的预算调拨条款尚无定论'),('The funding sheet records the amounts assigned to the previews','资金表记录各预览的分配金额')],
 [('The signed instruction prohibits pooling the two earmarked sums','签署的指令禁止合并两笔专用款'),('The signed instruction expressly permits pooling the two earmarked sums','签署的指令明确允许合并两笔专用款'),('The signed instruction leaves the pooling rule ambiguous','签署的指令对专用款是否可合并表述不明'),('The signed instruction refers to the two earmarked sums','签署的指令提及两笔专用款')]],
'COMPARE_SEPARATE_ALLOWANCES':[
 [('The report specification requires independent comparison of both remaining allowances','报告规范要求独立比较两项剩余额度'),('The report specification says independent comparison of the allowances is optional','报告规范说明独立比较额度为可选'),('The report specification has not resolved whether independent comparison is required','报告规范尚未确定是否要求独立比较额度'),('The report specification identifies both remaining allowances','报告规范标识了两项剩余额度')],
 [('The current assessment must evaluate the residual amounts individually','当前评估必须逐项评估剩余额度'),('The current assessment explicitly does not require individual evaluation of residual amounts','当前评估明确不要求逐项评估剩余额度'),('The current assessment leaves individual evaluation of residual amounts undecided','当前评估尚未决定是否逐项评估剩余额度'),('The current assessment records the residual amounts','当前评估记录剩余额度')],
 [('The reviewer demands a distinct comparison for each allowance','评审者要求每项额度单独比较'),('The reviewer expressly waives distinct comparisons for each allowance','评审者明确免除逐项单独比较要求'),('The reviewer has not decided whether distinct comparisons are needed','评审者尚未决定是否需要单独比较'),('The reviewer has copied the allowance figures','评审者已抄录额度数值')]]
}
import unicodedata,re
def norm(s):return unicodedata.normalize('NFKC',s).lower().strip()
def mask(s):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(s))
def typed(t):return json.dumps(t['requests'],sort_keys=True,ensure_ascii=False,separators=(',',':'))
seen=set();masked=set();types=set()
def remember(t):
 seen.add(norm(t['question']));masked.add(mask(t['question']));types.add(typed(t))
for r in read('adapt04-sealed/train-supervision.json')['rows']:remember(json.loads(r['messages'][1]['content'])['task'])
for r in read('adapt05-fresh-source.json')['rows']:remember(r['modelInput']['task'])
for r in read('adapt06-visible.json')['rows']:remember(json.loads(r['request']['messages'][1]['content'])['task'])
rows=[];groups=[]
for fi,(k,ps) in enumerate(patterns.items()):
 for pi,variants in enumerate(ps):
  g=f'adapt06-newfit-{fi}-{pi}';t=copy.deepcopy(anchor)
  t['requests'][0]['request'].update(quantity=23+fi,budgetCents=30100+1000*fi+100*pi)
  t['requests'][1]['request'].update(quantity=31+pi,budgetCents=39100+1000*fi+100*pi)
  assert typed(t) not in types;types.add(typed(t));members=[]
  for label,pair in zip('SOUI',variants):
   for li,lang in enumerate(('en','zh')):
    task=copy.deepcopy(t);task['language']=lang;sentence=pair[li]+('。' if li else '.')
    task['question']=('仅审核两项藏书预览的可行性。' if li else 'Review the feasibility of the two catalog previews only. ')+sentence
    assert norm(task['question']) not in seen and mask(task['question']) not in masked
    seen.add(norm(task['question']));masked.add(mask(task['question']))
    req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':sentence},'claim':reg[k]},ensure_ascii=False,separators=(',',':'))
    req=c.compile_request(req,reg);id=g+'-'+label+'-'+lang;members.append(id)
    rows.append({'id':id,'group':g,'label':label,'classWeight':1.0,'request':req})
  groups.append({'id':g,'claimKey':k,'members':members})
assert len(rows)==96 and collections.Counter(r['label'] for r in rows)==dict.fromkeys('SOIU',24)
for n,o in [('adapt06-fit-train.json',{'rows':rows,'groups':groups,'scope':'NEW_AUTHOR_CONSTRUCTED_TECHNICAL_FIT_ONLY','qualification':'NOT_QUALIFIED'} )]:
 (H/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('NEW_TRAIN',len(rows),'groups',len(groups),'balanced 24/class; prior scored source exclusion')
