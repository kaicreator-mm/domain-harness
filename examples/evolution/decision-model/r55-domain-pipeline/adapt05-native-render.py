import pathlib,json,hashlib,collections,sys
from jinja2 import Environment
from gguf import GGUFReader
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read('adapt05-native-protocol.json')
for n,v in p['pins'].items():assert sha(h/n)==v,n
rows=read('adapt05-native-train.json')['rows'];assert len(rows)==240
m=pathlib.Path(sys.argv[1]);assert sha(m)==p['modelSHA256']
r=GGUFReader(m);f=r.fields['tokenizer.chat_template'];template=f.parts[f.data[0]].tobytes().decode()
t=Environment().from_string(template);d=h/'rendered';d.mkdir(exist_ok=False)
manifest=[];meta=[]
for i,row in enumerate(rows):
 msg=row['request']['messages'];prompt=t.render(messages=msg,tools=[],bos_token='<s>',add_generation_prompt=True,enable_thinking=False)
 assert prompt.startswith('<s>') and prompt.endswith('<think>\n\n</think>\n\n')
 full=prompt+row['label']+'<|im_end|>'
 assert t.render(messages=msg+[{'role':'assistant','content':row['label']}],tools=[],bos_token='<s>',add_generation_prompt=False,enable_thinking=False)==full+'\n'
 k=f'T{i:03d}';a=d/(k+'.prompt');b=d/(k+'.full');a.write_text(prompt);b.write_text(full)
 manifest.extend([k,str(a),str(b)])
 meta.append({'captureId':k,'id':row['id'],'label':row['label'],'target':p['labelIds'][row['label']],'classWeight':row['classWeight'],'promptSHA256':sha(a),'fullSHA256':sha(b)})
(h/'manifest.txt').write_text('\n'.join(manifest)+'\n');(h/'render-meta.json').write_text(json.dumps(meta,indent=2)+'\n')
print('RENDERED',len(meta),'templateSHA256',hashlib.sha256(template.encode()).hexdigest(),'manifestSHA256',sha(h/'manifest.txt'),'metaSHA256',sha(h/'render-meta.json'),flush=True)
