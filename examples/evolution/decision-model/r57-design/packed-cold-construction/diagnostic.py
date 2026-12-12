"""CPU-only actual packed checkpoint construction diagnostic, no model forward.
Uses no input text, labels, workflow, GPU, or production runtime.
The buffer holder deliberately has no forward implementation.
"""
import gc,hashlib,json,os,pathlib,resource,sys,time
import torch
from transformers import AutoConfig,AutoModel
from transformers.models.llama.modeling_llama import LlamaRotaryEmbedding
from safetensors.torch import load_file
P=pathlib.Path
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  while b:=f.read(4<<20):h.update(b)
 return h.hexdigest()
def run(bits,mode):
 assert os.environ.get('CUDA_VISIBLE_DEVICES')==''
 assert not torch.cuda.is_available()
 torch.set_num_threads(2)
 assert sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2'
 root=P.home()/'.cache/domain-harness/v01110/r56-encoder-quant-export01'
 dest=root/f'q{bits}';mf=root/f'q{bits}-manifest.json'
 pin={8:'2f0eaf2833be327612f8b380077ca650668d1549b3eb9e68fa348973e5ceac8e',4:'8b8675280edbf8224c6e3916d5cb45f93016ae8dc28091dd28af685a1e199a0c'}[bits]
 assert sha(mf)==pin
 fs=json.loads(mf.read_text());assert set(fs)=={str(f.relative_to(dest)) for f in dest.rglob('*') if f.is_file()}
 for n,v in fs.items():
  f=dest/n;assert not f.is_symlink() and f.stat().st_size==v['bytes'] and sha(f)==v['sha256']
 t=time.monotonic()
 config=AutoConfig.from_pretrained(dest,local_files_only=True,trust_remote_code=False)
 assert config.model_type=='llama' and config.num_hidden_layers==18
 with torch.device('meta' if mode=='meta' else 'cpu'):
  m=AutoModel.from_config(config,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
 init=time.monotonic()-t
 # A nonpersistent RoPE buffer is not in a saved state_dict. Recreate from
 # exact config on CPU rather than copying uninitialized meta storage.
 if mode=='meta':m.rotary_emb=LlamaRotaryEmbedding(config,device=torch.device('cpu'))
 sd=load_file(str(dest/'encoder.safetensors'),device='cpu')
 count=0
 for i,layer in enumerate(m.layers):
  for n,b in list(layer.named_modules()):
   if not isinstance(b,torch.nn.Linear):continue
   par,key=n.rsplit('.',1);prefix=f'layers.{i}.{n}.';o,ii=b.weight.shape
   q,scale=sd[prefix+'qweight'],sd[prefix+'scale']
   assert q.shape==(o,ii//64,64 if bits==8 else 32) and scale.shape==(o,ii//64,1)
   assert q.dtype==(torch.int8 if bits==8 else torch.uint8) and scale.dtype==torch.float16
   z=torch.nn.Module();z.register_buffer('qweight',q);z.register_buffer('scale',scale)
   setattr(layer.get_submodule(par),key,z);count+=1
 assert count==126
 m.load_state_dict(sd,strict=True,assign=True);m.requires_grad_(False)
 load=time.monotonic()-t
 state=m.state_dict()
 assert set(state)==set(sd)
 assert all(v.device.type=='cpu' and v.shape==sd[k].shape and v.dtype==sd[k].dtype and v.data_ptr()==sd[k].data_ptr() for k,v in state.items())
 assert all(v.device.type=='cpu' for _,v in m.named_parameters()) and all(v.device.type=='cpu' for _,v in m.named_buffers())
 rope=LlamaRotaryEmbedding(config,device=torch.device('cpu'))
 assert torch.equal(rope.inv_freq,m.rotary_emb.inv_freq) and torch.equal(rope.original_inv_freq,m.rotary_emb.original_inv_freq)
 assert rope.attention_scaling==m.rotary_emb.attention_scaling
 print(json.dumps({'bits':bits,'construction':mode,'manifestSHA256':pin,'modelInitSeconds':init,'constructAndAssignSeconds':load,'peakProcessRssMiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,'matchedStateEntries':len(state),'linearHolders':count,'ropeBuffersExact':True,'noMetaRemaining':True,'forwardCalls':0,'gpuUsed':False,'qualification':False}),flush=True)
if __name__=='__main__':run(int(sys.argv[1]),sys.argv[2])
