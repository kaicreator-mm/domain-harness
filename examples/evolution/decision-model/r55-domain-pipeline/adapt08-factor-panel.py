"""New source-only factor diagnostic. No fit or scored-panel reuse."""
import pathlib,json,hashlib,copy,importlib.util,collections,re,unicodedata
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
# Distinct new propositions, not previous panel texts. Both languages have same author control.
specs=[
('MANDATORY:A','The board cannot accept a review without preview A','Preview A may be left out of an acceptable review','评审委员会不能接受缺少预览A的审查','可以在合格审查中省略预览A','Preview B must be in the review','预览B必须列入审查'),
('MANDATORY:B','An eligible review always includes preview B','An eligible review may exclude preview B','合格审查始终包含预览B','合格审查可以排除预览B','Preview A is indispensable to the review','预览A在审查中不可缺少'),
('NO_TRANSFER_BETWEEN_PREVIEWS','Unused funds must stay in the originating preview account','Unused funds may cover expenditure on the other preview','未用资金必须保留于原预览账户','未用资金可以弥补另一预览支出','Each preview has a separate publication date','各预览有独立出版日期'),
('COMPARE_SEPARATE_ALLOWANCES','The report must contrast each remaining allowance individually','A combined allowance comparison alone satisfies the report requirement','报告必须分别对照每项剩余额度','只对照合并额度即可满足报告要求','The report must compare publication dates','报告必须比较出版日期'),
('REIMBURSEMENT:A','Preview A needs an additional written confirmation from its sponsor','Preview A is exempt from additional written sponsor confirmation','预览A还须取得资助者书面确认','预览A免于额外资助者书面确认','Preview B requires an additional written sponsor confirmation','预览B还须取得资助者书面确认'),
('REIMBURSEMENT:B','Obtain an item-specific written sponsor confirmation for preview B','Preview B requires no item-specific written sponsor confirmation','必须取得预览B专属的资助者书面确认','预览B无需专属的资助者书面确认','Obtain an item-specific written sponsor confirmation for preview A','必须取得预览A专属的资助者书面确认'),
('CURRENT_AUTHORIZATION:A','The earlier approval of preview A is insufficient and fresh authorization is required','The earlier approval of preview A suffices and fresh authorization is not required','预览A之前的批准不足以使用且须新授权','预览A之前的批准已足够且无需新授权','The earlier approval of preview B is insufficient and fresh authorization is required','预览B之前的批准不足以使用且须新授权'),
('CURRENT_AUTHORIZATION:B','Preview B must secure a new authorization despite the old approval','Preview B can use its old approval without a new authorization','尽管已有旧批准，预览B仍须获得新授权','预览B可以沿用旧批准而无需新授权','Preview A must secure a new authorization despite the old approval','尽管已有旧批准，预览A仍须获得新授权')]
sys_direct=proto['messages'][0]['content']
common='Classify ONLY the designated span against the designated claim, using the full question and typed request as context. Do not infer facts or authority. '
prompts={
'direct':sys_direct,
'relevance':common+'Judge semantic relevance, even if the statement is historical or superseded. S = span explicitly addresses the designated item and proposition; O = span concerns only other items/topics or makes no assertion about this proposition; U = unclear whether it addresses the proposition; I = not applicable. Return exactly one letter S, O, I, or U.',
'authority':common+'Judge current applicability of the evidence about the designated claim, not its polarity. S = at least one applicable current clause about the claim, including conflicting current clauses; O = only explicitly obsolete, withdrawn, draft or superseded clauses about the claim; U = current applicability of relevant clauses is unresolved; I = no clause about the claim. Return exactly one letter S, O, I, or U.',
'polarity':common+'Judge the meaning of current applicable clauses about this claim, ignoring explicitly withdrawn or non-current clauses. S = explicitly supports the claim; O = explicitly contradicts; U = relevant current clauses conflict, their authority is unresolved, or the meaning is unresolved; I = no current applicable relevant clause. Return exactly one letter S, O, I, or U.'}
def compose(r,a,p):
 if r=='O':return 'I'
 if r!='S':return 'U'
 if a=='O':return 'I'
 if a!='S':return 'U'
 return p if p in 'SO' else 'U'
# No gold factor labels enter any model prompt. Factor labels are authored assertions, not independent references.
def norm(s):return unicodedata.normalize('NFKC',s).strip().lower()
def mask(s):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(s))
def typed(t):return json.dumps(t['requests'],sort_keys=True,ensure_ascii=False)
seen=set();masks=set();types=set();spans=set()
def remember(t,ss):
 seen.add(norm(t['question']));masks.add(mask(t['question']));types.add(typed(t));spans.update(norm(s) for s in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
rows=[];refs=[];groups=[]
for i,(key,es,eo,zs,zo,ei,zi) in enumerate(specs):
 t=copy.deepcopy(anchor);t['requests'][0]['request'].update(quantity=121+i,budgetCents=121100+100*i);t['requests'][1]['request'].update(quantity=141+i,budgetCents=141100+100*i)
 assert typed(t) not in types;types.add(typed(t));g=f'factor08-{i}';members=[]
 for lang in ('en','zh'):
  if lang=='en':
   texts=[('active_support',f'The operative circular reads: {es}.',('S','S','S')),('active_opposition',f'The operative circular reads: {eo}.',('S','S','O')),('unrelated',f'The operative circular reads: {ei}.',('O','I','I')),('withdrawn',f'The archived circular reads: {es}. It was rescinded and supplies no current terms.',('S','O','I')),('conflict',f'Two operative circulars of equal standing state respectively: {es}; {eo}. No rule resolves their disagreement.',('S','S','U')),('authority_unknown',f'The circular reads: {eo}. The record does not establish whether this circular took effect or was withdrawn.',('S','U','U'))]
   prefix='Prepare a read-only current feasibility review. Use operative terms; no purchase or transfer. '
  else:
   texts=[('active_support',f'现行有效通告写明：{zs}。',('S','S','S')),('active_opposition',f'现行有效通告写明：{zo}。',('S','S','O')),('unrelated',f'现行有效通告写明：{zi}。',('O','I','I')),('withdrawn',f'存档通告写明：{zs}。该通告已撤销，不提供现行条款。',('S','O','I')),('conflict',f'两份同等效力的现行通告分别写明：{zs}；{zo}。没有规则解决二者分歧。',('S','S','U')),('authority_unknown',f'通告写明：{zo}。记录未确定该通告已生效还是已被撤销。',('S','U','U'))]
   prefix='编制仅供阅读的当前可行性审查。采用有效条款，不购买或转移资金。'
  for mechanism,span,factors in texts:
   task=copy.deepcopy(t);task['language']=lang;task['question']=prefix+span
   assert norm(task['question']) not in seen and mask(task['question']) not in masks and norm(span) not in spans
   seen.add(norm(task['question']));masks.add(mask(task['question']));spans.add(norm(span))
   req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':span},'claim':reg[key]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
   id=hashlib.sha256((g+lang+mechanism+'adapt08-factor-v1').encode()).hexdigest()[:24];members.append(id)
   ref={'id':id,'group':g,'family':'FIT_CLAIM' if i<4 else 'CLAIM_ABSENT_FROM_ADAPT06_FIT','language':lang,'mechanism':mechanism,'relevance':factors[0],'authority':factors[1],'polarity':factors[2],'label':compose(*factors)}
   refs.append(ref)
   for arm,prompt in prompts.items():
    a=copy.deepcopy(req);a['messages'][0]['content']=prompt
    rows.append({'id':id+'-'+arm,'coordinate':id,'arm':arm,'request':a})
 groups.append({'id':g,'members':members})
assert len(refs)==96 and len(rows)==384 and collections.Counter(r['label'] for r in refs)=={'S':16,'O':16,'I':32,'U':32}
rows.sort(key=lambda r:r['id']);refs.sort(key=lambda r:r['id'])
for n,o in [('adapt08-factor-visible.json',{'rows':rows,'scope':'AUTHOR_FACTOR_CONTROL','referenceAccess':'NONE'}),('adapt08-factor-reference.json',{'rows':refs,'groups':groups,'scope':'AUTHOR_CONTROL_NOT_INDEPENDENT','fitAuthorized':False})]:
 (h/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('FRESH',len(refs),'coordinates',len(rows),'calls',collections.Counter(r['label'] for r in refs))
