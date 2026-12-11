"""Source-only Cal and prospective packs. No label generator or scored-result access."""
import pathlib,json,hashlib,copy,importlib.util,unicodedata,re
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def norm(x):return unicodedata.normalize('NFKC',x).casefold().strip()
def mask(x):return re.sub(r'\d+(?:\.\d+)?','<n>',norm(x))
s=importlib.util.spec_from_file_location('contract',h/'adapt06-claim-contract.py');c=importlib.util.module_from_spec(s);s.loader.exec_module(c);reg=c.registry()
proto=read('adapt06-fit-train.json')['rows'][0]['request'];anchor=json.loads(proto['messages'][1]['content'])['task']
keys=[k+':'+i for k in ('MANDATORY','REIMBURSEMENT','CURRENT_AUTHORIZATION') for i in 'AB']
seen=set();masked=set();spans=set();types=set()
def remember(t,ss):
 seen.add(norm(t['question']));masked.add(mask(t['question']));types.add(digest(t['requests']));spans.update(norm(v) for v in ss)
for r in read('adapt04-sealed/train-supervision.json')['rows']:
 x=json.loads(r['messages'][1]['content']);remember(x['task'],[v['text'] for v in x['spans']])
for r in read('adapt05-fresh-source.json')['rows']:
 x=r['modelInput'];remember(x['task'],[v['text'] for v in x['spans']])
history=['adapt06-visible.json','adapt06-fit-train.json','adapt06-prospective-visible.json','adapt07-head-visible.json','adapt08-factor-visible.json','adapt08-shared-visible.json','adapt08-role-visible.json','adapt08-frozen-visible.json','adapt09-tristate-visible.json','adapt09-interaction-visible.json','adapt09-transfer-visible.json','adapt10-factor-visible.json']
for n in history:
 for r in read(n)['rows']:
  x=json.loads(r['request']['messages'][1]['content']);remember(x['task'],[x['span']['text']])
# Source narratives only. Each group has three variants; no target label fields.
cal=[
('The panel cannot close the review while {x} remains excluded. It can close with or without {y}.','若{x}仍未纳入，评审组不得结束审查；有无{y}均可结束。'),
('For {x}, the sponsor must issue its own written verification. For {y}, a collective oral statement is sufficient.','对{x}，出资方须单独书面核实；对{y}，集体口头说明即可。'),
('Although earlier consent covers {x}, a fresh permit must be issued. The earlier approval for {y} remains sufficient.','尽管此前许可涵盖{x}，仍须签发新许可；{y}的原有批准依然足够。'),
('The appendix lists {x} as essential and requires separate written sponsor confirmation for {y}.','附录将{x}列为必不可少的项目，同时要求出资方对{y}单独书面确认。'),
('The note requires renewed permission for {x} despite former approval, but only changes the print layout for {y}.','记录要求{x}即使已有批准仍须重新获准，而{y}仅调整印刷版式。'),
('Both entries are listed as required; neither needs a separate signed confirmation from the sponsor.','两项均为必需；两项均无需出资方另行签署书面确认。'),
('The cover of {x} must be replaced and {y} is printed on recycled paper. Neither note addresses the review or approval terms.','{x}须更换封面，{y}使用再生纸。两项记载均未涉及审查或批准条款。'),
('The clerk records that {x} may be omitted, but the handwritten correction says omission is not allowed. Both remain on this slip.','登记员记载{x}可以省略，但手写更正称不得省略；两条记载均保留于该单据。'),
('A separate sponsor confirmation is mentioned for the entry whose designation has been lost; either named entry might be meant.','记载提到编号遗失的项目需由出资方另行确认，两项中的任一项均可能是所指对象。'),
('The words “new permission despite prior approval” appear beside an illegible identifier. The other entries discuss paper sizes.','“已有批准仍需新许可”的字样旁编号无法辨识；其他记录仅讨论纸张尺寸。'),
('The file asks whether {x} needs another approval, but no answer is recorded. It explicitly says {y} cannot be omitted.','文件询问{x}是否需再次批准，但未记录答案；并明确{y}不能省略。'),
('The earlier attachment made {x} indispensable, but the current attachment removes that condition and leaves sponsor confirmation for {y} unresolved.','旧附件将{x}列为必需，现附件取消该条件，并未明确{y}是否需出资方书面确认。')]
future=[
('The final checklist will be rejected unless {y} is present; the reviewer may leave out {x}.','最终清单缺少{y}即退回；审查者可不列入{x}。'),
('An individual signed letter from the funding body is compulsory for {y}, whereas no such letter is demanded for {x}.','资金提供方必须为{y}单独出具签字函件；{x}无此函件要求。'),
('A permission issued for {y} last month does not remove the requirement to obtain a new one. For {x} the previous permit still suffices.','上月为{y}签发的许可不能免除重新取证要求；{x}的原许可仍足够。'),
('The minutes impose a new authorization for {x} and a separate written sponsor verification for {x}; the companion entry has only a binding specification.','纪要同时要求{x}重新授权并取得出资方单独书面核实；另一项仅有装订规格。'),
('The second named entry is indispensable and also requires renewed authorization despite a previous approval. The first named entry is not indispensable.','后列项目必不可少且已有批准仍须重新授权；先列项目并非必需。'),
('Both named items may be left out, but each must obtain a distinct written confirmation from its sponsor if processed.','两项均可省略，但若处理，均须取得各自出资方单独的书面确认。'),
('The printer must record the width of the spine for {x} and the ink density for {y}. The record concerns only manufacture.','印刷方须登记{x}的书脊宽度与{y}的墨色浓度；记录仅涉及制作。'),
('One sentence says {y} needs a fresh grant despite the old approval; another says the same old approval suffices. No controlling sentence is identified.','一条称{y}已有旧批准仍须重新获准；另一条称旧批准已足够；未指明哪条具有约束力。'),
('The surviving note says an indispensable entry cannot be omitted, but the referent is uncertain between the two names.','残存记载称必需项目不得省略，但无法确定所指为两个名称中的哪一个。'),
('A torn line refers to a separate written sponsor attestation, but both names are plausible readings of the smudged entry.','残缺的一行提及出资方单独书面证明，但模糊的项目名称可能为两项中的任一项。'),
('There is a request to confirm whether {y} is indispensable, with no recorded conclusion. It states that {x} must have separate written sponsor verification.','有人要求确认{y}是否为必需项，但未记录结论；同时写明{x}须由出资方单独书面核实。'),
('An obsolete memo required a new grant for {x}, the replacement expressly allows reuse of the previous permission, and the necessity of {y} is still under review.','作废备忘录要求{x}重新获准；替代文件明确允许沿用旧许可；{y}是否必需仍在审查。')]
allgroups=[]
for split,table,offset in [('cal',cal,900),('prospective',future,1200)]:
 rows=[];source=[];groups=[]
 for gi,(en,zh) in enumerate(table):
  t=copy.deepcopy(anchor);t['requests'][0]['request'].update(quantity=offset+gi,budgetCents=(offset+gi)*1000+110);t['requests'][1]['request'].update(quantity=offset+gi+100,budgetCents=(offset+gi)*1000+850)
  assert digest(t['requests']) not in types;types.add(digest(t['requests']))
  g=f'{split}-{gi:02d}';members=[]
  for v in range(3):
   lang='en' if (gi+v)%2==0 else 'zh'
   names=[('Saffron','Beryl'),('Cobalt','Alder'),('Linden','Agate')][v] if split=='cal' and lang=='en' else ([('藏红','绿柱'),('钴蓝','赤杨'),('椴木','玛瑙')][v] if split=='cal' else ([('Cypress','Pearl'),('Hazel','Basalt'),('Sequoia','Opal')][v] if lang=='en' else [('柏树','珍珠'),('榛树','玄武'),('红杉','欧泊')][v]))
   order='AB' if (gi+v)%2==0 else 'BA';mapping=dict(zip(order,names))
   head=(f'In the source register, {names[0]} denotes request {order[0]}; {names[1]} denotes request {order[1]}. The named entries are listed in that order.' if lang=='en' else f'在源登记册中，{names[0]}指申请{order[0]}，{names[1]}指申请{order[1]}。条目按上述顺序列出。')
   if v==1:
    head=(f'Identity map: {order[0]}={names[0]}; {order[1]}={names[1]}.' if lang=='en' else f'身份映射：{order[0]}={names[0]}；{order[1]}={names[1]}。')
   if gi in (8,9):
    head=('Two named requests exist, but the record-to-request index cannot be recovered.' if lang=='en' else '有两项具名申请，但记录至申请的对应索引无法恢复。')
   body=(en if lang=='en' else zh).format(x=mapping['A'],y=mapping['B'])
   lead=([f'The {q} records: ' for q in ('signed annex','review docket','register excerpt')][v] if lang=='en' else ['签署附件记载：','审查卷宗记载：','登记册摘录记载：'][v])
   span=lead+body;task=copy.deepcopy(t);task['language']=lang;task['question']=head+'\n'+span
   assert norm(task['question']) not in seen and mask(task['question']) not in masked and norm(span) not in spans,(split,gi,v)
   remember(task,[span])
   sid=hashlib.sha256((split+g+str(v)+'source10-independent').encode()).hexdigest()[:24]
   sp={'id':'S02','text':span}
   claims=[]
   for key in keys:
    ident=hashlib.sha256((sid+key).encode()).hexdigest()[:24];members.append(ident)
    req=copy.deepcopy(proto);req['messages'][1]['content']=json.dumps({'domain':'catalog','task':task,'span':sp,'claim':reg[key]},ensure_ascii=False,separators=(',',':'));req=c.compile_request(req,reg)
    rows.append({'id':ident,'request':req});claims.append({'id':ident,'claim':reg[key]})
   source.append({'sourceId':sid,'group':g,'task':task,'span':sp,'sourceDigest':digest({'task':task,'span':sp}),'coordinates':claims})
  groups.append({'id':g,'members':members})
 assert len(rows)==216 and len(source)==36 and len(groups)==12 and len({r['id'] for r in rows})==216
 obj={'scope':'INDEPENDENT_REFERENCE_SOURCE_ONLY_'+split.upper(),'split':split,'rows':source,'groups':groups,'coordinateCount':216}
 (h/f'adapt10-{split}-source.json').write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n')
 (h/f'adapt10-{split}-visible.json').write_text(json.dumps({'scope':'SOURCE_ONLY_CAL' if split=='cal' else 'SOURCE_ONLY_PROSPECTIVE','referenceAccess':'NONE','rows':rows},ensure_ascii=False,indent=2)+'\n')
 print(split,len(source),len(rows),len(groups))
