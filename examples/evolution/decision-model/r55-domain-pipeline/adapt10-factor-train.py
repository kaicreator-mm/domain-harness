"""New author TRAIN-only crossed proposition/entity controls; exclude scored panels."""
import pathlib,json,hashlib,copy,importlib.util,collections,re,unicodedata
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def norm(x):return unicodedata.normalize('NFKC',x).casefold().strip()
def mask(x):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(x))
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
specs=[
 ('MANDATORY','the review checklist has to include {x} before acceptance is possible','the checklist may be accepted without {x}','验收前的评审清单必须列入{x}','评审清单即使缺少{x}亦可验收','the protective jacket of {x} uses matte paper','{x}的保护封套采用哑光纸'),
 ('REIMBURSEMENT','the disbursing party must provide an individual written confirmation of verification for {x}','the disbursing party may waive individual written confirmation of verification for {x}','拨款方须针对{x}提供单独的书面核实确认','拨款方可免除针对{x}的单独书面核实确认','the spine label of {x} is printed horizontally','{x}的书脊标签采用横向印刷'),
 ('CURRENT_AUTHORIZATION','the previous consent does not suffice for {x}; a newly issued authorization is necessary','{x} needs no newly issued authorization when the previous consent is valid','旧同意不足以授权{x}，必须取得新签发的许可','旧同意有效时{x}无须取得新签发的许可','the dust wrapper of {x} is transparent','{x}的防尘外套为透明材质')]
seen=set();masked=set();spans=set();types=set()
def remember(t,ss):
 seen.add(norm(t['question']));masked.add(mask(t['question']));types.add(digest(t['requests']));spans.update(norm(v) for v in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
for n in ['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json','adapt08-factor-visible.json','adapt08-shared-visible.json','adapt08-role-visible.json','adapt08-frozen-visible.json','adapt09-tristate-visible.json','adapt09-interaction-visible.json','adapt09-transfer-visible.json']:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
rows=[];refs=[];groups=[]
for fi,(family,ep,en,zp,zn,ew,zw) in enumerate(specs):
 for mi,mechanism in enumerate(('SINGLE','BOTH','LAYOUT','AMBIGUOUS')):
  t=copy.deepcopy(anchor);t['requests'][0]['request'].update(quantity=751+fi*4+mi,budgetCents=751100+fi*1000+mi*100);t['requests'][1]['request'].update(quantity=781+fi*4+mi,budgetCents=781100+fi*1000+mi*100)
  assert digest(t['requests']) not in types;types.add(digest(t['requests']));g=f'factor10-fit-{fi}-{mi}';members=[]
  for v in range(3):
   lang='en' if (fi+mi+v)%2==0 else 'zh';pos,neg,wrong=(ep,en,ew) if lang=='en' else (zp,zn,zw)
   names=[('Birch','Onyx'),('Pine','Amber'),('Larch','Jade')][v] if lang=='en' else [('桦木','黑玉'),('松树','琥珀'),('落叶松','翡翠')][v]
   order='AB' if (fi+v)%2==0 else 'BA';alias=dict(zip(order,names));role='AB'[(mi+v)%2];other='BA'[(mi+v)%2]
   head=(f'Identity map: {order[0]}={names[0]}; {order[1]}={names[1]}.' if lang=='en' else f'身份映射：{order[0]}={names[0]}；{order[1]}={names[1]}。')
   prop=pos if v!=1 else neg
   if mechanism=='SINGLE':body=prop.format(x=alias[role]);binding={role:'RELATED',other:'UNRELATED'}
   elif mechanism=='BOTH':
    body=pos.format(x=alias[role])+('; in a distinct clause, ' if lang=='en' else '；另有独立条款，')+neg.format(x=alias[other]);binding=dict.fromkeys('AB','RELATED')
   elif mechanism=='LAYOUT':body=wrong.format(x=alias[role]);binding=None
   else:
    head='The index connecting names and request identifiers is unavailable; either assignment remains possible.' if lang=='en' else '连接名称与申请编号的索引无法取得，两种对应关系均可能。'
    body=prop.format(x=names[0]);binding=dict.fromkeys('AB','UNKNOWN')
   lead=[['The attestation states ','The review attachment records ','The controlling memorandum says '],['The double-entry record states ','The paired clauses record ','The consolidated memorandum says '],['The production record states ','The packaging attachment records ','The material memorandum says '],['The indexless attestation states ','The damaged attachment records ','The unattributed memorandum says ']][mi][v] if lang=='en' else [['证明书写明：','审查附件记载：','约束备忘录说明：'],['双条目记录写明：','成对条款记载：','汇总备忘录说明：'],['生产记录写明：','包装附件记载：','材料备忘录说明：'],['无索引证明写明：','残缺附件记载：','无归属备忘录说明：']][mi][v]
   span=lead+body+('.' if lang=='en' else '。');task=copy.deepcopy(t);task['language']=lang;task['question']=head+'\n'+span
   assert norm(task['question']) not in seen and mask(task['question']) not in masked and norm(span) not in spans,(g,v)
   seen.add(norm(task['question']));masked.add(mask(task['question']));spans.add(norm(span))
   pair=f'{g}-{v}'
   for cf,*_ in specs:
    for cr in 'AB':
     req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':{'id':'S02','text':span},'claim':reg[cf+':'+cr]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
     match=cf==family and binding is not None
     ident=hashlib.sha256((pair+cf+cr+'factor10-train').encode()).hexdigest()[:24];members.append(ident)
     rows.append({'id':ident,'request':req})
     refs.append({'id':ident,'group':g,'sourceSpan':pair,'sourceFamily':family,'claimFamily':cf,'mechanism':mechanism,'language':lang,'proposition':'MATCH' if match else 'OTHER','binding':binding[cr] if match else None,'relevance':binding[cr] if match else 'UNRELATED'})
  groups.append({'id':g,'members':members})
assert len(rows)==216 and len(groups)==12 and len({r['sourceSpan'] for r in refs})==36
assert collections.Counter(r['proposition'] for r in refs)=={'MATCH':54,'OTHER':162}
assert collections.Counter(r['relevance'] for r in refs)=={'RELATED':27,'UNRELATED':171,'UNKNOWN':18}
for n,x in [('adapt10-factor-visible.json',{'scope':'AUTHOR_TRAIN_FACTOR_CONTROL','referenceAccess':'NONE','rows':rows}),('adapt10-factor-reference.json',{'scope':'AUTHOR_TRAIN_ONLY','rows':refs,'groups':groups})]:
 (h/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
print('TRAIN',len(rows),len(groups))
