"""Compile atomic train-only requests from exact sealed ADAPT04 supervision."""
import pathlib,json,hashlib,collections
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
assert sha('adapt04-sealed/train-supervision.json')=='1457ef39ec990b6fcdf10bd5d26743eb8f5a626e6daf90039d366f4b111b70f4'
train=read('adapt04-sealed/train-supervision.json')['rows'];pilot=read('adapt04-sealed/pilot-train-supervision.json')['rows']
assert len(train)==64 and len(pilot)==8
instruction='Classify ONLY the designated source span against the designated claim, using the full question and typed request as context. S = explicitly supports; O = explicitly contradicts; I = neither supports nor contradicts; U = ambiguous or mixed within this span. For NONE, explicit absence of extra obligations can support, generic caution alone cannot. An explicit incompatible obligation opposes NONE. Do not infer authority, invent facts, or make a tool call. Return exactly one letter: S, O, I, or U.'
def req(messages,grammar,max_tokens):return dict(messages=messages,temperature=0,seed=154,max_tokens=max_tokens,stream=False,chat_template_kwargs={'enable_thinking':False},grammar=grammar)
counts=collections.Counter();allrows=[];rows=[];ref=[]
for r in train:
 obj=json.loads(r['messages'][1]['content']);v=json.loads(r['target'])
 assert len(v)==len(obj['spans'])==3 and all(len(s)==len(obj['claims'])==10 for s in v)
 for j,s in enumerate(v):
  for i,y in enumerate(s):
   counts[y]+=1
   atomic={'domain':obj['domain'],'task':obj['task'],'span':obj['spans'][j],'claim':obj['claims'][i]}
   id=r['id']+f':{j}:{i}'
   allrows.append({'id':id,'sourceId':r['id'],'taskDigest':r['taskDigest'],'group':r['group'],'spanIndex':j,'claimIndex':i,'label':y,'request':req([{'role':'system','content':instruction},{'role':'user','content':json.dumps(atomic,ensure_ascii=False,separators=(',',':'))}],'root ::= "S" | "O" | "I" | "U"',8)})
assert counts=={'I':1688,'S':64,'O':168}
# One equal-mass weight for each observed category; U absent, no fabricated targets.
weights={k:sum(counts.values())/(len(counts)*v) for k,v in counts.items()}
for r in allrows:r['classWeight']=weights[r['label']]
assert abs(sum(r['classWeight'] for r in allrows)-1920)<1e-8
for r in pilot:
 v=json.loads(r['target']);candidates=[a for a in allrows if a['sourceId']==r['id']]
 # Select same substantive span for all three positions, fixed first occurrence.
 j=next(j for j,s in enumerate(v) if 'S' in s and 'O' in s and 'I' in s)
 for k in ['S','O','I']:
  a=next(a for a in candidates if a['spanIndex']==j and a['label']==k)
  rows.append({'id':a['id'],'kind':'atomic','request':a['request']})
  ref.append({k:a[k] for k in ['id','sourceId','taskDigest','group','spanIndex','claimIndex','label']})
 rows.append({'id':r['id'],'kind':'joint','request':req(r['messages'],r['grammar'],160)})
assert len(rows)==32 and len(ref)==24 and collections.Counter(r['label'] for r in ref)=={'S':8,'O':8,'I':8}
for n,x in [('adapt05-atomic-inputs.json',{'rows':rows}),('adapt05-atomic-train-reference.json',{'rows':ref,'scope':'TRAIN_ONLY_DIAGNOSTIC'}),('adapt05-atomic-weighted-supervision.json',{'rows':allrows,'weights':weights,'scope':'TRAIN_ONLY_CANDIDATE_NOT_FIT_AUTHORIZATION','U':'ABSENT_NO_TRAIN_TARGET'})]:
 (h/n).write_text(json.dumps(x,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'trainAtomic':len(allrows),'weights':weights,'pilotAtomic':24,'joint':8,'labels':dict(counts)}))
