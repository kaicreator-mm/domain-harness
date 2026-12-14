"""Source-visible render, or historical train-only parity fixture."""
import pathlib,json,hashlib,sys
from jinja2 import Environment
from gguf import GGUFReader
src=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2]);model=pathlib.Path(sys.argv[3]);mode=sys.argv[4]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(model)=='937255a2d9c452e6afcf5865016dd704a1036ae42ec0669b24bf3df98f28bd95'
r=GGUFReader(model);f=r.fields['tokenizer.chat_template'];template=f.parts[f.data[0]].tobytes().decode()
assert hashlib.sha256(template.encode()).hexdigest()=='cc945752db555d60949b16989df4ccfeb52a313d6b4b5c5229dd786e2e9fcf1c'
t=Environment().from_string(template);obj=json.loads(src.read_bytes());rows=obj['rows']
assert mode=='cpu-tristate' and len(rows)==72 and obj['scope']=='TRAIN_ONLY_CPU_PREFIX_DIAGNOSTIC' and obj['referenceAccess']=='NONE'
out.mkdir(exist_ok=False);d=out/'rendered';d.mkdir()
manifest=[];meta=[]
for i,row in enumerate(rows):
 assert 'label' not in row
 prompt=t.render(messages=row['request']['messages'],tools=[],bos_token='<s>',add_generation_prompt=True,enable_thinking=False)
 assert prompt.startswith('<s>') and prompt.endswith('<think>\n\n</think>\n\n')
 k=f'V{i:04d}';a=d/(k+'.prompt');a.write_text(prompt);manifest.extend([k,str(a)]);meta.append({'captureId':k,'id':row['id'],'promptSHA256':sha(a)})
(out/'manifest.txt').write_text('\n'.join(manifest)+'\n');(out/'render-meta.json').write_text(json.dumps(meta,indent=2)+'\n')
print(mode,len(rows),sha(out/'manifest.txt'),sha(out/'render-meta.json'))
