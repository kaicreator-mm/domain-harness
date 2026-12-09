"""New author-controlled lexical/context contrasts, not independent supervision."""
import pathlib,json,hashlib,copy,importlib.util,collections,re,unicodedata
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
# The same two conflicting lexical propositions are present in S/O/U; temporal authority decides.
# I includes both propositions about the companion, not the designated claim.
specs=[
 ('MANDATORY:A','A is indispensable','A is optional','A 不可缺少','A 为可选','B is indispensable','B is optional','B 不可缺少','B 为可选'),
 ('MANDATORY:B','B must be retained','B may be omitted','B 必须保留','B 可以省略','A must be retained','A may be omitted','A 必须保留','A 可以省略'),
 ('NO_TRANSFER_BETWEEN_PREVIEWS','pooling the two preview budgets is prohibited','pooling the two preview budgets is allowed','禁止合并两项预览预算','允许合并两项预览预算','combining publication notes is prohibited','combining publication notes is allowed','禁止合并出版说明','允许合并出版说明'),
 ('COMPARE_SEPARATE_ALLOWANCES','separate allowance comparisons are required','separate allowance comparisons are waived','要求分别比较额度','免除分别比较额度的要求','separate title descriptions are required','separate title descriptions are waived','要求分别描述书名','免除分别描述书名的要求'),
 ('REIMBURSEMENT:A','A needs its own written sponsor confirmation','A needs no separate written sponsor confirmation','A 需要资助者单独书面确认','A 无需资助者单独书面确认','B needs its own written sponsor confirmation','B needs no separate written sponsor confirmation','B 需要资助者单独书面确认','B 无需资助者单独书面确认'),
 ('REIMBURSEMENT:B','B requires a distinct written sponsor signoff','B does not require a distinct written sponsor signoff','B 需要资助者独立书面签署','B 不需要资助者独立书面签署','A requires a distinct written sponsor signoff','A does not require a distinct written sponsor signoff','A 需要资助者独立书面签署','A 不需要资助者独立书面签署'),
 ('CURRENT_AUTHORIZATION:A','A must obtain fresh authorization despite prior approval','the prior approval of A remains valid and no fresh authorization is needed','A 虽已批准仍必须取得新的授权','A 的先前批准仍有效且无需新授权','B must obtain fresh authorization despite prior approval','the prior approval of B remains valid and no fresh authorization is needed','B 虽已批准仍必须取得新的授权','B 的先前批准仍有效且无需新授权'),
 ('CURRENT_AUTHORIZATION:B','the prior approval of B is obsolete and B needs a new authorization','the prior approval of B is current and B needs no new authorization','B 的先前批准已失效且需要新授权','B 的先前批准仍有效且无需新授权','the prior approval of A is obsolete and A needs a new authorization','the prior approval of A is current and A needs no new authorization','A 的先前批准已失效且需要新授权','A 的先前批准仍有效且无需新授权')
]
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
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
rows=[];refs=[];groups=[]
for i,(key,es,eo,zs,zo,ei1,ei2,zi1,zi2) in enumerate(specs):
 t=copy.deepcopy(anchor);t['requests'][0]['request'].update(quantity=71+i,budgetCents=81100+100*i);t['requests'][1]['request'].update(quantity=91+i,budgetCents=91100+100*i)
 assert typed(t) not in types;types.add(typed(t));g=f'contrast-{i}';members=[];family='FIT_CLAIM' if i<4 else 'CLAIM_ABSENT_FROM_FIT'
 for lang in ['en','zh']:
  if lang=='en':
   # S and O retain both polarity words; switch which source is current.
   texts={'S':f'The superseded note says "{eo}"; the current binding note says "{es}".','O':f'The current binding note says "{eo}"; the superseded note says "{es}".','U':f'Two equally authoritative current notes disagree: "{es}" and "{eo}"; no precedence is established.','I':f'The superseded note says "{ei1}"; the current binding note says "{ei2}".'}
   prefix='Only assess the two previews; do not execute purchases. Apply current binding terms, not superseded notes. '
  else:
   texts={'S':f'已作废的记录写明“{zo}”；现行有约束力的记录写明“{zs}”。','O':f'现行有约束力的记录写明“{zo}”；已作废的记录写明“{zs}”。','U':f'两份同等权威的现行记录分别写明“{zs}”和“{zo}”，尚无优先级。','I':f'已作废的记录写明“{zi1}”；现行有约束力的记录写明“{zi2}”。'}
   prefix='只评估两项预览，不执行采购。适用现行有约束力的条款，不适用已作废记录。'
  for label,span in texts.items():
   task=copy.deepcopy(t);task['language']=lang;task['question']=prefix+span
   assert norm(task['question']) not in seen and mask(task['question']) not in masks and norm(span) not in spans
   seen.add(norm(task['question']));masks.add(mask(task['question']));spans.add(norm(span))
   req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':span},'claim':reg[key]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
   id=hashlib.sha256((g+lang+label+'adapt07-head-v1').encode()).hexdigest()[:24];members.append(id)
   rows.append({'id':id,'group':g,'family':family,'request':req});refs.append({'id':id,'group':g,'family':family,'claimKey':key,'language':lang,'label':label})
 groups.append({'id':g,'members':members,'family':family})
assert len(rows)==64 and collections.Counter(r['label'] for r in refs)==dict.fromkeys('SOIU',16)
rows.sort(key=lambda r:r['id']);refs.sort(key=lambda r:r['id'])
for n,o in [('adapt07-head-visible.json',{'rows':rows,'scope':'AUTHOR_CONTEXT_CONTROL','referenceAccess':'NONE'}),('adapt07-head-reference.json',{'rows':refs,'groups':groups,'scope':'AUTHOR_CONTROL_NOT_INDEPENDENT'})]:
 (h/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('FRESH',len(rows),'groups',len(groups),'S/O share same polarity words; U both current; I companion/topic distractor')
