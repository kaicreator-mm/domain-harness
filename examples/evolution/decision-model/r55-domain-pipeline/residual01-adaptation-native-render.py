"""Render exact GGUF template (CPU-only); use historical native prompt lengths as parity witness."""
import pathlib,json,hashlib,sys
from jinja2 import Environment
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(h/'train-supervision.json')=='1457ef39ec990b6fcdf10bd5d26743eb8f5a626e6daf90039d366f4b111b70f4'
assert sha(h/'evaluation-visible-requests.json')=='8ac4be200143193a86152edb525334f700325b38366cca1f800a458697e2b860'
def render(messages,gen):
 return template.render(messages=messages,add_generation_prompt=gen,enable_thinking=False,tools=[],bos_token='')
template=Environment().from_string((h/'template.jinja').read_text())
train=read('train-supervision.json')['rows'];ev=read('evaluation-visible-requests.json')['rows'];hist=read('historical-prompt-witness.json')['rows']
assert len(train)==64 and len(ev)==48 and len(hist)==47
out=h/'rendered';out.mkdir(exist_ok=False)
lines=[];meta=[]
def save(k,s):
 p=out/k;p.write_text(s,encoding='utf-8');lines.extend([k,str(p)])
for kind,rows in [('train',train),('eval',ev),('historical',hist)]:
 for i,r in enumerate(rows):
  key=f'{kind}-{i:03d}'
  messages=r['messages'] if kind=='train' else r['request']['messages']
  prompt=render(messages,True)
  assert prompt.endswith('<|channel>thought\n<channel|>')
  save(key+'.prompt',prompt)
  m={'id':r['id'],'kind':kind,'key':key,'promptSHA256':sha(out/(key+'.prompt'))}
  if kind=='train':
   # Inference generation prefix is retained; historical assistant-history rendering omits the empty thought channel.
   tail='<|channel>thought\n<channel|>';base=prompt[:-len(tail)]
   history=render(messages+[{'role':'assistant','content':r['target']}],False)
   assert history==base+r['target']+'<turn|>\n'
   full=prompt+r['target']+'<turn|>'
   save(key+'.full',full);m['fullSHA256']=sha(out/(key+'.full'))
  elif kind=='historical':m['nativePromptTokens']=r['promptTokens']
  meta.append(m)
(h/'render-manifest.txt').write_text('\n'.join(lines)+'\n')
(h/'render-meta.json').write_text(json.dumps(meta,indent=2)+'\n')
print('rendered',len(meta),'sequence files',len(lines)//2)
