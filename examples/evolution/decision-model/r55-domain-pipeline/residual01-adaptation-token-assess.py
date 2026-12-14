import pathlib,json,hashlib,sys,collections
h=pathlib.Path(sys.argv[1]);read=lambda n:json.loads((h/n).read_bytes());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
meta=read('render-meta.json');toks={}
for line in (h/'tokens.tsv').read_text().splitlines():
 k,*ids=line.split('\t');assert k not in toks;toks[k]=list(map(int,ids));assert toks[k][0]==2 and toks[k].count(2)==1
assert len(toks)==223
train=[];ev=[];hist=[];counts=collections.Counter();eog=set()
for m in meta:
 k=m['key'];p=toks[k+'.prompt'];assert len(p)+160<=4096
 if m['kind']=='train':
  f=toks[k+'.full'];assert f[:len(p)]==p and len(f)>len(p)+1;assert len(f)<=2048
  a=f[len(p):];eog.add(a[-1]);counts.update(a)
  train.append({'id':m['id'],'promptTokens':len(p),'fullTokens':len(f),'assistantTargetTokenIds':a,'positions':list(range(len(p)-1,len(f)-1)),'promptSHA256':m['promptSHA256'],'fullSHA256':m['fullSHA256']})
 elif m['kind']=='eval':ev.append({'id':m['id'],'promptTokens':len(p),'promptSHA256':m['promptSHA256']})
 else:hist.append({'id':m['id'],'native':m['nativePromptTokens'],'reconstructed':len(p),'match':len(p)==m['nativePromptTokens']})
assert len(train)==64 and len(ev)==48 and len(hist)==47
assert len(eog)==1
pilot=read('pilot-train-supervision.json')['rows'];pi={r['id'] for r in pilot};selected=[r for r in train if r['id'] in pi];assert len(selected)==8
o={'schema':'dh-r55-adapt04-native-token-preflight/v1','status':'VOCAB_ONLY_TOKEN_BOUNDARY_PASS' if all(r['match'] for r in hist) else 'HISTORICAL_TEMPLATE_PARITY_MISMATCH','trainRows':64,'evalVisibleRows':48,'historicalNativePromptLengthMatched':sum(r['match'] for r in hist),'historicalNativePromptLengthTotal':47,'trainPromptRange':[min(r['promptTokens'] for r in train),max(r['promptTokens'] for r in train)],'trainFullRange':[min(r['fullTokens'] for r in train),max(r['fullTokens'] for r in train)],'totalAssistantTargetTokens':sum(len(r['assistantTargetTokenIds']) for r in train),'pilotExpressions':8,'pilotTargetTokens':sum(len(r['assistantTargetTokenIds']) for r in selected),'endCandidateTokenIds':sorted(eog),'train':train,'evaluationVisible':ev,'historical':hist,'templateSHA256':sha(h/'template.jinja'),'nativeTokensSHA256':sha(h/'tokens.tsv'),'fitUpdates':0,'modelCalls':0,'evalLabelsRead':False,'limits':'Native GGUF vocab-only tokenization; Jinja render independently reconstructed, historical prompt token length parity (not token sequence parity). No logits, training, or inference. EOG candidate must be verified by actual capture before fit.'}
print(json.dumps(o,indent=2))
