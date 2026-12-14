"""Separate actual pruned resident-memory and forward parity research."""
import pathlib,sys,json,time,contextlib,fcntl,subprocess,gc
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
def main():
    torch.set_num_threads(2);t=time.monotonic();out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    ss=['Please explain why this theorem holds.','Show a complete worked example.','Give me questions without answers.','Review the solution I wrote.','Arrange lessons in a useful sequence.','Check what I remember.','I have not specified a goal.','请解释这个定理成立的原因。','展示完整的已解例题。','给我不附答案的练习。','检查我写的解法。','合理安排课程顺序。','检查我记得哪些内容。','我还没有明确目标。']
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        ids=[tok.apply_chat_template([{'role':'system','content':'Classify the requested tutoring assistance, not its answer.'},{'role':'user','content':s}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for s in ss]
        lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
        q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.requires_grad_(False);m.to('cuda').eval()
        def feat():
            with torch.no_grad():
                z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
                return torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
        layers=list(m.model.layers);refs={}
        for d in (42,34,26,18):
            m.model.layers=torch.nn.ModuleList(layers[:d]);m.config.num_hidden_layers=d
            refs[d]=feat().cpu()
        m.model.layers=torch.nn.ModuleList(layers);m.config.num_hidden_layers=42;del layers;gc.collect();torch.cuda.empty_cache()
        result={}
        for d in (42,34,26,18):
            m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:d]);m.config.num_hidden_layers=d
            gc.collect();torch.cuda.empty_cache();torch.cuda.synchronize()
            resident=torch.cuda.memory_allocated()/(1<<20)
            weights=sum(p.numel()*p.element_size() for p in m.parameters())
            torch.cuda.reset_peak_memory_stats()
            a=feat();torch.cuda.synchronize()
            parity=float((a.cpu()-refs[d]).abs().max());need(parity<=1e-6,'PARITY')
            del a;ts=[]
            for _ in range(7):
                s=time.monotonic();a=feat();torch.cuda.synchronize();ts.append(time.monotonic()-s);del a
            result[str(d)]={'residentAllocatedMiB':resident,'parameterBytes':weights,'peakAllocatedMiB':torch.cuda.max_memory_allocated()/(1<<20),'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'medianSeconds':sorted(ts)[3],'maxFeatureDelta':parity}
            need(time.monotonic()-t<240 and torch.cuda.max_memory_reserved()/(1<<20)<14336,'BUDGET')
    summary={'scope':'TECHNICAL_PHYSICAL_RESIDENCY_AND_FORWARD_PARITY','rows':len(ss),'timedPassesPerDepth':7,'results':result,'seconds':time.monotonic()-t,'notes':'same model in descending depth, dropped layer references; lm_head retained, no file export or quality score'}
    (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
