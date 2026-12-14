"""Research-only 30-block prefix artifact; retain original quantized bytes."""
import sys,pathlib,hashlib,json,re
from gguf import GGUFReader,GGUFWriter,GGUFValueType
src,dst=map(pathlib.Path,sys.argv[1:3])
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
expected='ec2d5801640099e97d8d7e8003ad4d81f336e757811f03a26173dddf386602fd'
assert sha(src)==expected and not dst.exists() and src!=dst
r=GGUFReader(src);assert r.fields['general.architecture'].contents()=='llama' and r.fields['llama.block_count'].contents()==42 and len(r.tensors)==381
keep=[];drop=[]
for t in r.tensors:
 m=re.match(r'^blk\.(\d+)\.',t.name)
 if m and int(m[1])>=30:drop.append(t)
 else:keep.append(t)
assert len(keep)==273 and len(drop)==108 and {t.name for t in keep if not t.name.startswith('blk.')}=={'output.weight','output_norm.weight','token_embd.weight'}
w=GGUFWriter(dst,'llama',endianess=r.endianess)
for k,f in r.fields.items():
 if k.startswith('GGUF.') or k=='general.architecture':continue
 val=f.contents()
 if k=='llama.block_count':val=30
 if k=='general.name':val='MiniCPM5 2.6B prefix30 research only'
 if k=='general.size_label':continue
 w.add_key_value(k,val,f.types[0],sub_type=f.types[-1] if f.types[0]==GGUFValueType.ARRAY else None)
for t in keep:w.add_tensor_info(t.name,t.data.shape,t.data.dtype,t.data.nbytes,t.tensor_type)
w.write_header_to_file();w.write_kv_data_to_file();w.write_ti_data_to_file()
for t in keep:w.write_tensor_data(t.data,tensor_endianess=r.endianess)
w.close()
b=GGUFReader(dst);assert b.fields['llama.block_count'].contents()==30
assert len(b.tensors)==273
for t,u in zip(keep,b.tensors):
 assert t.name==u.name and t.tensor_type==u.tensor_type and t.shape.tolist()==u.shape.tolist()
 assert hashlib.sha256(t.data).digest()==hashlib.sha256(u.data).digest(),t.name
for k,f in r.fields.items():
 if k.startswith('GGUF.') or k in ('llama.block_count','general.name','general.size_label'):continue
 assert f.types==b.fields[k].types and f.contents()==b.fields[k].contents(),k
assert sha(src)==expected
print(json.dumps({'status':'PREFIX_ARTIFACT_BYTE_VERIFIED','baseSHA256':expected,'prefixSHA256':sha(dst),'baseBytes':src.stat().st_size,'prefixBytes':dst.stat().st_size,'retainedTensors':len(keep),'removedTensors':len(drop),'retainedTensorBytesExact':True,'retainedMetadataExactExceptDeclared':True,'blocksBefore':42,'blocksAfter':30,'outputHeadRetained':True,'qualification':'NOT_QUALIFIED'},indent=2))
