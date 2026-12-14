"""Matched claim/span role swaps; new train-only controls, no scored panel fit."""
import pathlib,json,hashlib,copy,importlib.util,collections,re,unicodedata
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
# Equal claim and span role marginals in each language/group. The only difference within a fixed-span pair is designated claim.
specs=[
 ('MANDATORY','the feasibility submission must include preview {r}','the feasibility submission may omit preview {r}','可行性提交材料必须列入预览{r}','可行性提交材料可以不列入预览{r}'),
 ('REIMBURSEMENT','a separate written sponsor endorsement is needed for preview {r}','preview {r} is exempted from separate written sponsor endorsement','预览{r}须有单独的资助者书面背书','预览{r}免除单独的资助者书面背书'),
 ('CURRENT_AUTHORIZATION','preview {r} requires newly issued authorization despite its earlier approval','the earlier approval for preview {r} remains sufficient without newly issued authorization','预览{r}即使曾获批准也须取得新签发的授权','预览{r}先前的批准仍足够无需新签发授权')]
def norm(x):return unicodedata.normalize('NFKC',x).casefold().strip()
def mask(x):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(x))
def typed(t):return json.dumps(t['requests'],sort_keys=True,ensure_ascii=False)
seen=set();masks=set();spans=set();types=set()
def remember(t,ss):
 seen.add(norm(t['question']));masks.add(mask(t['question']));types.add(typed(t));spans.update(norm(s) for s in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json','adapt08-factor-visible.json','adapt08-shared-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
rows=[];refs=[];groups=[]
for fi,(family,ep,en,zp,zn) in enumerate(specs):
 for mi,mechanism in enumerate(('CURRENT_POS','CURRENT_NEG','INACTIVE','UNKNOWN')):
  t=copy.deepcopy(anchor);g=f'role08-{fi}-{mi}';t['requests'][0]['request'].update(quantity=211+fi*4+mi,budgetCents=211100+fi*1000+mi*100);t['requests'][1]['request'].update(quantity=241+fi*4+mi,budgetCents=241100+fi*1000+mi*100)
  assert typed(t) not in types;types.add(typed(t));members=[]
  for lang in ('en','zh'):
   for spanrole in 'AB':
    pos,neg=(ep,en) if lang=='en' else (zp,zn)
    pos,neg=pos.format(r=spanrole),neg.format(r=spanrole)
    if lang=='en':
     span={'CURRENT_POS':f'The ratified instruction specifies that {pos}.','CURRENT_NEG':f'The ratified instruction specifies that {neg}.','INACTIVE':f'The annulled memorandum previously specified that {pos}; it has no operative force.','UNKNOWN':f'A memorandum specifies that {neg}; its adoption status is unavailable.'}[mechanism]
     prefix='Prepare a feasibility opinion on both previews without taking any operational action. '
    else:
     span={'CURRENT_POS':f'经批准的指示明确规定{pos}。','CURRENT_NEG':f'经批准的指示明确规定{neg}。','INACTIVE':f'已废止的备忘录原先规定{pos}；现已无约束效力。','UNKNOWN':f'一份备忘录规定{neg}；未能取得其获采纳状态。'}[mechanism]
     prefix='仅就两项预览编制可行性意见，不采取任何实际操作。'
    task=copy.deepcopy(t);task['language']=lang;task['question']=prefix+span
    assert norm(task['question']) not in seen and mask(task['question']) not in masks and norm(span) not in spans
    seen.add(norm(task['question']));masks.add(mask(task['question']));spans.add(norm(span))
    for claimrole in 'AB':
     key=family+':'+claimrole;req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':span},'claim':reg[key]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
     id=hashlib.sha256((g+lang+spanrole+claimrole+'role08-fit').encode()).hexdigest()[:24];members.append(id)
     rows.append({'id':id,'request':req});refs.append({'id':id,'group':g,'claimFamily':family,'mechanism':mechanism,'language':lang,'spanRole':spanrole,'claimRole':claimrole,'relevance':'RELATED' if spanrole==claimrole else 'UNRELATED'})
  groups.append({'id':g,'members':members})
assert len(rows)==96 and len(groups)==12 and collections.Counter(r['relevance'] for r in refs)=={'RELATED':48,'UNRELATED':48}
rows.sort(key=lambda r:r['id']);refs.sort(key=lambda r:r['id'])
for n,o in [('adapt08-role-visible.json',{'rows':rows,'scope':'TRAIN_ONLY_ROLE_SWAP_CONTROL','referenceAccess':'NONE'}),('adapt08-role-reference.json',{'rows':refs,'groups':groups,'scope':'AUTHOR_TRAIN_ONLY','qualification':'NOT_QUALIFIED'})]:
 (h/n).write_text(json.dumps(o,ensure_ascii=False,indent=2)+'\n')
print('ROLE',len(rows),len(groups),'48 same-span opposite-claim pairs')
