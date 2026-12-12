"""Frozen semantic atomic classifier, bilingual consistency, authored diagnostic only."""
import pathlib,sys,json,contextlib,fcntl,time,subprocess,re,itertools
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from train import need,sha,verify_model
sys.path.insert(0,str(root.parent/'education-pilot'))
from metrics import FIELDS
import torch
from transformers import AutoModelForCausalLM,AutoTokenizer
from safetensors.torch import save_file
fresh=[
[("put the central idea into everyday words","用日常语言说说这个核心想法"),("tell me why this rule makes sense","告诉我这条规则为什么说得通"),("describe the reason behind this relationship","说明这种关系背后的原因"),("make this topic easier to comprehend","让这个主题更容易弄明白")],
[("show how a particular question reaches its final result","展示一道具体题如何得到最终结果"),("take one concrete problem through every stage","把一道具体题从头推到尾"),("include a finished illustration of the procedure","给出这个操作步骤的成品演示"),("let me observe one question being answered","让我观看一道题是如何作答的")],
[("set some questions for me to attempt without help","出几道让我不借助提示作答的题"),("give me tasks whose answers I must find myself","给我几项必须自己找出答案的任务"),("provide new questions without revealing the results","提供新题但不要揭晓结果"),("let me apply the method independently","让我独自运用这个方法")],
[("inspect the answer I have written and suggest changes","检查我写好的答案并提出修改意见"),("tell me where my completed reasoning is mistaken","指出我已完成的推理错在哪里"),("review the work I turned in","审阅我交上去的作业"),("identify flaws in the steps I used","找出我所用步骤中的缺陷")],
[("arrange the topics in an order for future lessons","为后续课程安排主题顺序"),("decide how to distribute the material over several days","决定如何把材料分配到几天内学习"),("outline a progression through the course","列出这门课程的循序学习安排"),("organize a timetable for covering the material","组织一份学完材料的时间安排")],
[("find which parts I already understand","查明哪些部分我已经懂了"),("probe my present ability before starting","开始前探查我当前的能力"),("identify what I can and cannot recall","确定我能记起和不能记起哪些知识"),("measure my existing competence in this topic","衡量我在这个主题上已有的能力")],
[("I want assistance but have no particular request","我想得到协助但没有具体请求"),("I am unsure what sort of support to request","我不确定该请求哪一种支持"),("there is something I need help with but I have not said what","我有事情需要帮助但尚未说明是什么"),("can we discuss my needs before I name a task","能否先讨论我的需要再指定任务")]]
def atom(s):
    return re.sub(r'^(please |请)', '',re.split(r'[:：]',s,maxsplit=1)[-1].strip(),flags=re.I).rstrip('.。?!？')
def main():
    torch.manual_seed(56012);torch.set_num_threads(2);t=time.monotonic()
    out=P(sys.argv[1]);base=P.home()/'.cache/domain-harness/v01110'
    tr=root.parent/'education-pilot'/'train.jsonl'
    need(sha(tr)=='f6c57e319ce91de374557ef8d4025f11cdd4fd85332e5807f31dcd014fedfae7','TRAIN_PIN')
    fit=[json.loads(s) for s in tr.read_text().splitlines()][:768]
    need(len(fit)==768 and all('-fit-' in r['group'] for r in fit),'SPLIT')
    seen=set();pairs=[]
    for i in range(0,len(fit),2):
        a,b=fit[i:i+2];need(a['group']==b['group'] and a['lang']=='en' and b['lang']=='zh' and a['target']==b['target'],'PAIR')
        if a['slice'] not in ('single','ask'):continue
        k=6 if a['target']['ask'] else FIELDS.index(a['target']['focus'][0])
        pair=(atom(a['question']),atom(b['question']))
        if pair not in seen:seen.add(pair);pairs.append((k,*pair))
    test=[(k,*v) for k,vs in enumerate(fresh) for v in vs]
    need(len(test)==28 and not {x.casefold() for _,a,b in pairs for x in (a,b)}&{x.casefold() for _,a,b in test for x in (a,b)},'OVERLAP')
    (out/'data.json').write_text(json.dumps({'fit':pairs,'diagnostic':test},ensure_ascii=False,indent=2))
    with contextlib.ExitStack() as es:
        for lock in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lock.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
        need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
        model=base/'r56-cpm2-fp16-42433e90'
        verify_model(model,model.with_suffix('.manifest.json'),'3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844')
        need(sha(P(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH')
        m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:34]);m.config.num_hidden_layers=34;m.requires_grad_(False);m.to('cuda').eval()
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
        def encode(items):
            texts=[s for _,a,b in items for s in (a,b)];xs=[]
            for i in range(0,len(texts),32):
                ids=[tok.apply_chat_template([{'role':'system','content':'Classify the requested tutoring assistance, not its answer.'},{'role':'user','content':s}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False) for s in texts[i:i+32]]
                lens=torch.tensor([len(q) for q in ids],device='cuda');w=int(lens.max());need(w<=256,'TOKEN')
                q=torch.tensor([v+[pad]*(w-len(v)) for v in ids],device='cuda');mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
                with torch.no_grad():
                    z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
                    xs.append(torch.nn.functional.normalize(z[torch.arange(len(ids),device='cuda'),lens-1],dim=1))
            x=torch.cat(xs).reshape(len(items),2,-1);need(bool(torch.isfinite(x).all()),'FINITE');return x
        torch.cuda.reset_peak_memory_stats()
        x=encode(pairs);y=torch.tensor([k for k,_,_ in pairs],device='cuda')
        init=torch.nn.Linear(x.shape[-1],7,device='cuda').state_dict();heads={}
        for name,weight in [('CE',0.),('CE_pair',.25)]:
            h=torch.nn.Linear(x.shape[-1],7,device='cuda');h.load_state_dict(init);opt=torch.optim.AdamW(h.parameters(),lr=.01,weight_decay=.01)
            for step in range(48):
                opt.zero_grad();z=h(x);loss=torch.nn.functional.cross_entropy(z.reshape(-1,7),y[:,None].expand(-1,2).reshape(-1))
                loss=loss+weight*(z[:,0].log_softmax(-1)-z[:,1].log_softmax(-1)).square().mean()
                need(bool(torch.isfinite(loss)),'LOSS');loss.backward();opt.step()
            heads[name]={k:v.detach().cpu().contiguous() for k,v in h.state_dict().items()};save_file(heads[name],str(out/(name+'.safetensors')))
        z=encode(test);centers=torch.stack([x[y==k].reshape(-1,x.shape[-1]).mean(0) for k in range(7)])
        preds={'centroid':(z@torch.nn.functional.normalize(centers,dim=1).T).argmax(-1).cpu().tolist()}
        for name,state in heads.items():
            h=torch.nn.Linear(x.shape[-1],7,device='cuda');h.load_state_dict(state);preds[name]=h(z).argmax(-1).cpu().tolist()
        peak=torch.cuda.max_memory_reserved()/(1<<20);need(peak<14336,'VRAM')
    results={};combos=list(itertools.combinations(range(6),2))+list(itertools.combinations(range(6),3))
    for name,pr in preds.items():
        correct=sum(pr[i][j]==v[0] for i,v in enumerate(test) for j in (0,1));match=sum(a==b for a,b in pr);multi=fp=fn=total=0
        for n,ks in enumerate(combos):
            for j in (0,1):
                outk={pr[k*4+(n+k)%4][j] for k in ks}-{6};multi+=outk==set(ks);fp+=len(outk-set(ks));fn+=len(set(ks)-outk);total+=1
        results[name]={'atomicExact':correct,'atomicRows':56,'pairAgreement':match,'pairs':28,'composedExact':multi,'composedRows':total,'fp':fp,'fn':fn}
    summary={'scope':'AUTHOR_DIAGNOSTIC_FROZEN_HEAD_ONLY_ORACLE_SPANS','fitPairs':len(pairs),'freshPairs':len(test),'headUpdates':96,'backboneUpdates':0,'peakReservedMiB':peak,'seconds':time.monotonic()-t,'results':results}
    (out/'summary.json').write_text(json.dumps(summary,indent=2));print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
