"""Source-visible render, or historical train-only parity fixture."""
import pathlib,json,hashlib,sys
from jinja2 import Environment
from gguf import GGUFReader
src=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);model=pathlib.Path(sys.argv[3]);mode=sys.argv[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(model)=='ec2d5801640099e97d8d7e8003ad4d81f336e757811f03a26173dddf386602fd'
r=GGUFReader(model);f=r.fields['tokenizer.chat_template'];template=f.parts[f.data[0]].tobytes().decode()
assert hashlib.sha256(template.encode()).hexdigest()=='cc945752db555d60949b16989df4ccfeb52a313d6b4b5c5229dd786e2e9fcf1c'
t=Environment().from_string(template);obj=json.loads(src.read_bytes());rows=obj['rows']
if mode=='train-parity':rows=[x for x in rows if x['kind']=='atomic'];assert len(rows)==24
else:assert mode=='fresh-visible' and len(rows)==1850 and obj['referenceAccess']=='NONE' and not obj['dispatchAuthorized']
out.mkdir(exist_ok=False);d=out/'rendered';d.mkdir()
manifest=[];meta=[]
for i,row in enumerate(rows):
 assert 'label' not in row
 prompt=t.render(messages=row['request']['messages'],tools=[],bos_token='<s>',add_generation_prompt=True,enable_thinking=False)
 assert prompt.startswith('<s>') and prompt.endswith('<think>\n\n</think>\n\n')
 k=f'V{i:04d}';a=d/(k+'.prompt');a.write_text(prompt);manifest.extend([k,str(a)]);meta.append({'captureId':k,'id':row['id'],'promptSHA256':sha(a)})
(out/'manifest.txt').write_text('\n'.join(manifest)+'\n');(out/'render-meta.json').write_text(json.dumps(meta,indent=2)+'\n')
print(mode,len(rows),sha(out/'manifest.txt'),sha(out/'render-meta.json'))
