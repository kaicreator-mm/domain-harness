import pathlib,sys,json,contextlib,fcntl,time,subprocess,math
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model,make_lora
from panel import FIT,TEST,TRAIN_FRAMES,TEST_FRAMES,build,simple
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
def main():
    torch.manual_seed(56016);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    fit=build(FIT,TRAIN_FRAMES,'fit');dev=build(TEST,TEST_FRAMES,'dev')
    need(len(fit)==216 and len(dev)==288,'DATA')
    need(len({r['question'] for r in fit+dev})==504,'UNIQUE')
    for n,rr in [('fit',fit),('dev',dev)]: (out/(n+'.json')).write_text(json.dumps(rr,ensure_ascii=False,indent=2))
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90';verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH');m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:34]);m.config.num_hidden_layers=34;m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def pack(rr):
            ids=[tok.apply_chat_template([{'role':'system','content':'Classify the utterance role: current request, explicitly excluded request, or background statement. Do not answer the utterance.'},{'role':'user','content':r['question']}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for r in rr]
            lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
            q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long();return q,mask,lens
        def enc(p):
            q,mask,lens=p
            z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            return torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
        def features(rr):
            with torch.no_grad():return torch.cat([enc(pack(rr[i:i+24])) for i in range(0,len(rr),24)])
        torch.cuda.reset_peak_memory_stats();x=features(fit);y=torch.tensor([r['role'] for r in fit],device='cuda')
        h=torch.nn.Linear(x.shape[-1],3,device='cuda');init={k:v.detach().clone() for k,v in h.state_dict().items()}
        gen=torch.Generator().manual_seed(56016);batches=[ix for _ in range(3) for ix in torch.randperm(len(fit),generator=gen).split(12)]
        opt=torch.optim.AdamW(h.parameters(),lr=.01,weight_decay=.01)
        for ix in batches:
            opt.zero_grad();loss=torch.nn.functional.cross_entropy(h(x[ix]),y[ix]);need(bool(torch.isfinite(loss)),'LOSS');loss.backward();opt.step()
        head={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};save_file(head,str(out/'head.safetensors'))
        h.load_state_dict(init);params={}
        for i in range(30,34):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);w=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,w)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
        need(len(params)==24,'LORA_LAYOUT')
        opt=torch.optim.AdamW([{'params':list(params.values()),'lr':5e-5},{'params':list(h.parameters()),'lr':.01}],weight_decay=.01)
        updates=0
        for ix in batches:
            opt.zero_grad(set_to_none=True);z=enc(pack([fit[i] for i in ix.tolist()]));loss=torch.nn.functional.cross_entropy(h(z),y[ix]);need(bool(torch.isfinite(loss)),'LOSS');(loss*64).backward()
            with torch.no_grad():
                grads=[v.grad for v in list(params.values())+list(h.parameters())];need(all(g is not None and g.dtype==torch.float32 for g in grads),'GRAD')
                for g in grads:g.div_(64)
                norm=float(torch.linalg.vector_norm(torch.stack([torch.linalg.vector_norm(g,dtype=torch.float64) for g in grads])));need(math.isfinite(norm),'GRAD_FINITE')
                for g in grads:g.mul_(min(1.,1./(norm+1e-6)))
            opt.step();updates+=1;need(torch.cuda.max_memory_reserved()/(1<<20)<14336 and time.monotonic()-t<270,'BUDGET')
        tensors={k:v.detach().cpu().contiguous() for k,v in params.items()};need(any(bool(v.abs().any()) for k,v in tensors.items() if k.endswith('.b')),'ACTUAL_UPDATE')
        tensors.update({'head.'+k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()});save_file(tensors,str(out/'adapter.safetensors'))
        # No diagnostic scoring before training; matched feature passes.
        with torch.no_grad():
            a=h(features(dev)).argmax(1).cpu().tolist()
            for k,v in params.items():
                if k.endswith('.b'):v.zero_()
            h.load_state_dict(head);z=features(dev);b=h(z).argmax(1).cpu().tolist()
            centers=torch.stack([x[y==i].mean(0) for i in range(3)]);c=(z@torch.nn.functional.normalize(centers,dim=1).T).argmax(1).cpu().tolist()
        peak=torch.cuda.max_memory_reserved()/(1<<20)
    def metric(pr):
        cm=[[sum(r['role']==i and v==j for r,v in zip(dev,pr)) for j in range(3)] for i in range(3)]
        return {'exact':sum(cm[i][i] for i in range(3)),'rows':len(dev),'confusion':cm,'falseActive':cm[1][0]+cm[2][0],'missActive':cm[0][1]+cm[0][2],'pairAgreement':sum(pr[i]==pr[i+1] for i in range(0,len(pr),2))}
    results={k:metric(v) for k,v in [('D0_fit_lexical',[simple(r['question']) for r in dev]),('centroid',c),('CE_head',b),('CE_LoRA',a)]}
    g=[v==r['role'] for r,v in zip(dev,a)];f=[v==r['role'] for r,v in zip(dev,b)]
    summary={'scope':'AUTHOR_SYNTHETIC_ROLE_CONTRAST_NOT_END_TO_END','fitRows':len(fit),'devRows':len(dev),'headUpdates':len(batches),'loraUpdates':updates,'adapterTensors':len(params),'peakReservedMiB':peak,'seconds':time.monotonic()-t,'results':results,'paired':{'gain':sum(i and not j for i,j in zip(g,f)),'loss':sum(j and not i for i,j in zip(g,f))}}
    (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
