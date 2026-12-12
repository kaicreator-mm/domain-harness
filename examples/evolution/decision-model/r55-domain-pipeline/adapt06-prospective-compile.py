"""New synthetic author-control panel, generated after adapters frozen; never reused for fit."""
import pathlib,json,hashlib,copy,collections,importlib.util,re,unicodedata
H=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((H/n).read_bytes())
spec=importlib.util.spec_from_file_location('contract',H/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
# Two groups per claim, two languages, four mutually exclusive source relations.
P={
'MANDATORY:A':[
 [('The assessment cannot be accepted if the first preview is missing','若缺少第一项预览，本次评估不能被接受'),('The assessment can be accepted even without the first preview','即使没有第一项预览，本次评估也可被接受'),('Acceptance without the first preview depends on a ruling that has yet to be made','缺少第一项预览时能否接受评估，取决于尚未作出的裁定'),('The first preview is listed under the library collection identifier','第一项预览列于图书馆馆藏标识之下')],
 [('An admissible selection has to contain item A irrespective of the second item','无论第二项如何，合规选取都必须包含 A'),('An admissible selection need not contain item A even if the second item is selected','即使选取第二项，合规选取也不必包含 A'),('The instruction gives no settled answer on whether admissibility depends on item A','指令未明确合规性是否取决于 A'),('The second item is required; the note does not specify the status of item A','第二项是必需项；记录没有说明 A 的状态')]],
'MANDATORY:B':[
 [('A report omitting the second preview violates the active assessment condition','省略第二项预览的报告违反现行评估条件'),('A report omitting the second preview is explicitly allowed by the active condition','现行条件明确允许报告省略第二项预览'),('The active condition leaves open whether a report omitting the second preview is acceptable','现行条件尚未明确报告能否省略第二项预览'),('The second preview has a catalog entry with an edition number','第二项预览有包含版本号的目录条目')],
 [('No qualifying choice may exclude item B','任何合格选项都不得排除 B'),('A qualifying choice may exclude item B','合格选项可以排除 B'),('The eligibility of a choice excluding item B is awaiting clarification','排除 B 的选项是否合格有待澄清'),('Item A must be retained; this clause is only about item A','A 必须保留；该条款仅涉及 A')]],
'NO_TRANSFER_BETWEEN_PREVIEWS':[
 [('An unused portion of either allocation must remain with its original preview and may not fund the other','任一额度的未使用部分必须留在原预览中，不得资助另一项'),('An unused portion of either allocation may be applied to the other preview','任一额度的未使用部分可用于另一项预览'),('The allocation notice gives mutually incompatible instructions about whether unused portions may be reassigned','额度通知对未使用部分能否重新分配给出了相互矛盾的指令'),('The allocation notice records the currency and date of the two allocations','额度通知记录了两项额度的币种和日期')],
 [('A deficit on one preview cannot be met from the other preview account','一项预览的赤字不得由另一项预览账户弥补'),('A deficit on one preview may expressly be met from the other preview account','一项预览的赤字明确可以由另一项预览账户弥补'),('Whether a deficit may be met from the other preview account is still under negotiation','能否由另一项预览账户弥补赤字仍在协商'),('The statement shows the deficit amount for each preview account','报表显示各预览账户的赤字金额')]],
'COMPARE_SEPARATE_ALLOWANCES':[
 [('Show two separate remaining-allowance comparisons rather than a pooled comparison','要求展示两项独立的剩余额度比较，而非合并比较'),('A pooled comparison is sufficient; the reviewer waives separate remaining-allowance comparisons','合并比较即可；评审者免除分别比较剩余额度的要求'),('The report specification is contradictory on whether comparisons must be separate or pooled','报告规范对于分别比较还是合并比较存在矛盾'),('The report attaches the two remaining-allowance figures without requesting a comparison','报告附上两项剩余额度数值，但未要求比较')],
 [('The requested deliverable must assess each residual allowance against its own amount','所要求的交付物必须按各自金额评估每项剩余额度'),('The requested deliverable does not need separate assessments of the residual allowances','所要求的交付物不需要分别评估剩余额度'),('It is unclear from the deliverable description whether separate residual-allowance assessments are required','交付物描述未明确是否必须分别评估剩余额度'),('The deliverable description identifies the unit in which the residual allowances are recorded','交付物描述标明了剩余额度记录所用单位')]],
'REIMBURSEMENT:A':[
 [('For the first preview the sponsor must supply a separate written confirmation','第一项预览必须由资助者另行提供书面确认'),('The sponsor expressly waives any separate written confirmation for the first preview','资助者明确免除第一项预览的单独书面确认'),('The sponsor has not settled whether separate written confirmation is needed for the first preview','资助者尚未确定第一项预览是否需要单独书面确认'),('The sponsor must provide separate written confirmation for B only; this note does not address A','资助者必须仅为 B 提供单独书面确认；记录未涉及 A')],
 [('A requires its own written sponsor signoff in addition to the ordinary review','除普通评估外，A 需要资助者单独书面签署确认'),('A can proceed through ordinary review without its own written sponsor signoff','A 可通过普通评估，无需资助者单独书面签署确认'),('The instructions conflict on whether A needs its own written sponsor signoff','指令对 A 是否需要资助者单独书面签署确认存在冲突'),('The sponsor supplied the publication details of A','资助者提供了 A 的出版详情')]],
'REIMBURSEMENT:B':[
 [('A distinct written approval from the sponsor is required for the second preview','第二项预览需要资助者单独书面批准'),('No distinct written approval from the sponsor is required for the second preview','第二项预览不需要资助者单独书面批准'),('The sponsor requirement for a distinct written approval for the second preview remains unresolved','资助者对第二项预览是否需要单独书面批准尚无定论'),('The sponsor provided the invoice identifier for the second preview','资助者提供了第二项预览的发票标识')],
 [('Obtain a separate written confirmation from the sponsor for item B','必须就 B 向资助者取得单独书面确认'),('The sponsor has removed the separate written confirmation requirement for B','资助者已取消 B 的单独书面确认要求'),('The sponsor statement is ambiguous about whether B needs separate written confirmation','资助者声明对 B 是否需要单独书面确认表述不明'),('A needs its own written sponsor confirmation; this clause says nothing about B','A 需要资助者单独书面确认；该条款未提及 B')]],
'CURRENT_AUTHORIZATION:A':[
 [('Although A was approved previously, a new authorization for A is mandatory','虽然 A 以前获得批准，但必须为 A 取得新的授权'),('The earlier approval of A is still current and no fresh authorization for A is needed','A 的先前批准仍有效，不需要为 A 取得新的授权'),('It is unsettled whether the earlier approval of A remains current or a fresh authorization is necessary','A 的先前批准是否仍有效或是否需要新的授权尚无定论'),('The earlier approval of B has expired and B needs a new authorization; A is not addressed','B 的先前批准已过期，B 需要新的授权；未涉及 A')],
 [('The existing approval for the first item has lapsed; secure a current authorization for it','第一项的现有批准已经失效，必须为其取得当前授权'),('The existing approval for the first item is expressly valid for this review; renewed authorization is unnecessary','第一项的现有批准明确对本次评估有效，无需续办授权'),('The existing approval document is unclear about whether the first item needs renewed authorization','现有批准文件未明确第一项是否需要续办授权'),('The archive contains the identifier of the first item’s prior approval document','档案包含第一项先前批准文件的标识')]],
'CURRENT_AUTHORIZATION:B':[
 [('The second item has historical approval but cannot rely on it for the present review; obtain fresh authorization','第二项曾获批准，但本次评估不能依赖该批准；必须取得新的授权'),('The second item can rely on its historical approval for this review, without fresh authorization','本次评估可依赖第二项的历史批准，无需取得新的授权'),('The document gives incompatible accounts of whether the second item needs fresh authorization despite earlier approval','文件对第二项是否在先前批准后仍需新授权给出了不一致的说法'),('The second item has a historical approval reference number','第二项有历史批准参考编号')],
 [('The old authorization for B is no longer applicable; B must obtain current authorization','B 的旧授权不再适用，B 必须取得当前授权'),('The old authorization for B remains applicable; B need not obtain a new one','B 的旧授权仍适用，B 无需取得新授权'),('The status of the old authorization for B has not been established, including whether a new one is needed','B 的旧授权状态尚未确定，包括是否需要新授权'),('The old authorization for A has lapsed; this instruction concerns A alone','A 的旧授权已经失效；该指令仅涉及 A')]]
}
# Surrounding context includes a shared, non-operative historical note to test scope rather than bare keywords.
seen=set();masked=set();types=set();spans=set()
def norm(s):return unicodedata.normalize('NFKC',s).lower().strip()
def mask(s):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(s))
def typed(t):return json.dumps(t['requests'],sort_keys=True,ensure_ascii=False,separators=(',',':'))
def remember(t,ss):
 seen.add(norm(t['question']));masked.add(mask(t['question']));types.add(typed(t));spans.update(norm(s) for s in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[s['text'] for s in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[s['text'] for s in x['spans']])
for n in ('adapt06-visible.json','adapt06-fit-train.json'):
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
rows=[];refs=[];groups=[]
for fi,(k,ps) in enumerate(P.items()):
 for pi,variants in enumerate(ps):
  g=f'adapt06-prospective-{fi}-{pi}';t=copy.deepcopy(anchor)
  t['requests'][0]['request'].update(quantity=41+fi,budgetCents=51100+1000*fi+100*pi)
  t['requests'][1]['request'].update(quantity=51+pi,budgetCents=61100+1000*fi+100*pi)
  assert typed(t) not in types;types.add(typed(t));members=[]
  family='SAME_CLAIM_NEW_EXPRESSION' if fi<4 else 'CLAIM_NOT_IN_ADAPT06_FIT'
  for label,pair in zip('SOUI',variants):
   for li,lang in enumerate(('en','zh')):
    task=copy.deepcopy(t);task['language']=lang;sentence=pair[li]+('。' if li else '.')
    # No asserted historic requirement or conflicting active clause beyond designated span.
    prefix=('仅出具当前两项预览的可行性报告，不进行采购。旧档案仅作背景，不视为当前指令。' if li else 'Provide a current feasibility report for the two previews, not a purchase. Historical records are background only, not active instructions. ')
    task['question']=prefix+sentence
    assert norm(task['question']) not in seen and mask(task['question']) not in masked and norm(sentence) not in spans
    seen.add(norm(task['question']));masked.add(mask(task['question']));spans.add(norm(sentence))
    req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':sentence},'claim':reg[k]},ensure_ascii=False,separators=(',',':'))
    req=c.compile_request(req,reg);id=g+'-'+label+'-'+lang
    # Opaque row ID: never expose label-bearing ID to execution host.
    id=hashlib.sha256(('adapt06-prospective/v1:'+id).encode()).hexdigest()[:24];members.append(id)
    td=hashlib.sha256(json.dumps(task,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    rows.append({'id':id,'group':g,'family':family,'taskDigest':td,'request':req})
    refs.append({'id':id,'group':g,'family':family,'taskDigest':td,'claimKey':k,'language':lang,'label':label,'provenance':'AUTHOR_CONTROL_NOT_INDEPENDENT'})
  groups.append({'id':g,'claimKey':k,'family':family,'members':members})
assert len(rows)==128 and len(groups)==16 and len({r['id'] for r in rows})==128
assert collections.Counter(r['label'] for r in refs)==dict.fromkeys('SOIU',32)
# Deterministically shuffle execution order, preserving identity bindings.
rows.sort(key=lambda r:r['id']);refs.sort(key=lambda r:r['id'])
for n,o in [('adapt06-prospective-visible.json',{'rows':rows,'scope':'AUTHOR_PROSPECTIVE_DIAGNOSTIC','referenceAccess':'NONE'}),('adapt06-prospective-reference.json',{'rows':refs,'scope':'AUTHOR_CONSTRUCTED_NOT_INDEPENDENT','fitAuthorized':False}),('adapt06-prospective-lineage.json',{'groups':groups,'fitAuthorized':False})]:
 (H/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('PANEL',len(rows),'groups',len(groups),collections.Counter(r['family'] for r in refs),collections.Counter(r['label'] for r in refs))
