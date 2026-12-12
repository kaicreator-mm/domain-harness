"""Fresh-process exact adapter reload, after terminal unattended campaign only.
No fitting, no threshold optimization, no automatic adoption.
"""
import sys,pathlib,json,os,contextlib,fcntl,subprocess,time,unicodedata,math
P=pathlib.Path;ROOT=P(__file__).resolve().parent
sys.path.insert(0,str(ROOT.parent))
from train import need,sha,save,verify_model,make_lora
from metrics import FIELDS,parse_text,decode_factor,score
PLAN='6baf463d1e22d86ddbdc982dbac9c4c1af7e398fbaa82943ebc126564df1e510'
PANEL='9b7b9cb07f27ea62f78a9289059c8340f27baedb23c7dbf545f2b04fe27107d6'
CORPUS='9691c85612ae141714e1569ce5c1cc47b836c74bb44dc1026bfb0ebde9e57bbf'
SYSTEM='Classify the requested inventory information, not the inventory facts. Return JSON with focus (a list from availability, partial_quantity, shortfall, reservation_authority, stock_evidence, policy_evidence), or ask=true and empty focus when the request cannot be resolved. Never predict stock, permission consumption, reservation or executable action.'
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def preflight(camp,arm):
    planpath=ROOT.parent/'overnight/plan.json'
    need(sha(planpath)==PLAN,'PLAN_PIN');plan=json.loads(planpath.read_bytes())
    ledger=json.loads((camp/'campaign.json').read_bytes())
    need(ledger['status']=='QUEUE_TERMINAL' and ledger['planSHA256']==PLAN and ledger['corpusSHA256']==CORPUS,'WAIT_FOR_TERMINAL_CAMPAIGN')
    need(not any(x['status']=='CLAIMED' for x in ledger['stages']),'UNRESOLVED_STAGE')
    panelpath=ROOT/'diagnostic.json';need(sha(panelpath)==PANEL,'PANEL_PIN')
    panel=json.loads(panelpath.read_bytes());need(panel['scope']=='AUTHOR_DIAGNOSTIC_NOT_INDEPENDENT' and len(panel['rows'])==64,'PANEL_SCOPE')
    trainpath=camp/'corpus/train.jsonl';need(sha(trainpath)==CORPUS,'CORPUS_PIN')
    train={norm(json.loads(l)['question']) for l in trainpath.read_text().splitlines()}
    need(not train.intersection(norm(r['question']) for r in panel['rows']),'EXACT_TEXT_OVERLAP')
    if arm=='base':return plan,ledger,panel['rows'],None,None
    stage=next(x for x in plan['stages'] if x['id']==arm)
    evt=next(x for x in ledger['stages'] if x['stage']==arm)
    complete=evt['status']=='COMPLETE' and evt['exitCode']==0
    partial=arm in ('joint-sft','mlp-factor','mlp-factor-ask') and evt['status']=='SKIPPED_FAILED_NO_RETRY' and evt['exitCode']==1
    need(complete or partial,'ARM_NOT_ELIGIBLE')
    rp=camp/arm/'receipt.json';need(sha(rp)==evt['receiptSHA256'],'RECEIPT_PIN')
    rec=json.loads(rp.read_bytes());need(rec['stage']==arm and rec['status']==('COMPLETE' if complete else 'FAILED_NO_RETRY') and rec['corpusSHA256']==CORPUS and rec['modelManifestSHA256']==plan['model_manifest_sha256'],'RECEIPT_IDENTITY')
    adapter=camp/arm/'adapter.safetensors';need(sha(adapter)==rec['adapterSHA256'] and 0<rec['checkpointUpdates']<=rec['updates'],'ADAPTER_PIN')
    need(rec['checkpointTrainingSeconds']<=rec['actualTrainingSeconds'] and evt['updates']==rec['updates'],'CHECKPOINT_COST')
    if complete:need(rec['checkpointUpdates']==rec['updates'],'FINAL_CHECKPOINT')
    else:need('non-finite' in rec['error'] and rec['checkpointUpdates']<rec['updates'],'PARTIAL_SCOPE')
    rec['evaluationClass']='FINAL_COMPLETE' if complete else 'PARTIAL_PRE_FAILURE_CHECKPOINT'
    return plan,ledger,panel['rows'],stage,rec
def main():
    need(len(sys.argv)==4,'ARGS campaign arm output')
    camp,arm,out=P(sys.argv[1]),sys.argv[2],P(sys.argv[3])
    need(not out.exists(),'RESULT_EXISTS')
    plan,ledger,panel,s,rec=preflight(camp,arm)
    need(sha(P(sys.prefix)/'requirements.lock')==plan['environment_lock_sha256'],'ENV_PIN')
    model=P.home()/'.cache/domain-harness/v01110/r56-cpm2-fp16-42433e90'
    verify_model(model,model.with_suffix('.manifest.json'),plan['model_manifest_sha256'])
    os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1')
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    from safetensors.torch import load_file
    tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
    with contextlib.ExitStack() as es:
        for p in [P.home()/'.cache/v100-shared-lease/lease.lock',P.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(p.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        gpu=subprocess.check_output(['nvidia-smi','--query-gpu=name,memory.used','--format=csv,noheader,nounits'],text=True).strip().splitlines()
        need(len(gpu)==1 and 'V100' in gpu[0] and int(gpu[0].split(',')[1])<100,'GPU_BUSY')
        need(torch.cuda.is_available() and torch.cuda.get_device_capability(0)==(7,0),'SM70')
        m=AutoModelForCausalLM.from_pretrained(model,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager').to('cuda')
        m.requires_grad_(False);m.eval()
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'MODEL_ARCH')
        head=None
        if s:
            params={}
            for i in range(42-s['layers'],42):
                layer=m.model.layers[i]
                for name,b in list(layer.named_modules()):
                    if name.split('.')[-1] not in s['modules']:continue
                    need(isinstance(b,torch.nn.Linear),'MODULE_TYPE')
                    parent,key=name.rsplit('.',1);w=make_lora(torch)(b,s['rank']);setattr(layer.get_submodule(parent),key,w)
                    for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(w,n)
            if s['objective']=='factor':
                head=torch.nn.Linear(m.config.hidden_size,7,device='cuda',dtype=torch.float32)
                params.update({'head.weight':head.weight,'head.bias':head.bias})
            state=load_file(str(camp/arm/'adapter.safetensors'))
            need(set(state)==set(params) and sum(x.numel() for x in params.values())==rec['parameters'],'ADAPTER_LAYOUT')
            with torch.no_grad():
                for k,p in params.items():
                    need(state[k].shape==p.shape and state[k].dtype==p.dtype and bool(torch.isfinite(state[k]).all()),'ADAPTER_TENSOR')
                    p.copy_(state[k])
            m.eval()
            if head is not None:head.eval()
        raw={};pred={};times=[]
        for j,r in enumerate(panel):
            ids=tok.apply_chat_template([{'role':'system','content':SYSTEM},{'role':'user','content':r['question']}],tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
            need(isinstance(ids,list) and 0<len(ids)<=512,'PROMPT_LIMIT')
            x=torch.tensor([ids],device='cuda');torch.cuda.synchronize();t=time.monotonic()
            with torch.inference_mode():
                if head is None:
                    y=m.generate(input_ids=x,attention_mask=torch.ones_like(x),max_new_tokens=96,do_sample=False,use_cache=True)
                    raw[r['id']]=tok.decode(y[0,len(ids):],skip_special_tokens=True).strip()
                    pred[r['id']]=parse_text(raw[r['id']])
                else:
                    logits=head(m.model(input_ids=x,use_cache=False).last_hidden_state[0,-1].float()).tolist()
                    raw[r['id']]=logits;pred[r['id']]=decode_factor(logits)
            torch.cuda.synchronize();times.append(time.monotonic()-t)
            if (j+1)%16==0:print('EVAL_ROWS',arm,j+1,flush=True)
        result={'arm':arm,'scope':'AUTHOR_DIAGNOSTIC_NOT_INDEPENDENT','qualification':'NOT_QUALIFIED','panelSHA256':PANEL,'corpusSHA256':CORPUS,'modelManifestSHA256':plan['model_manifest_sha256'],'adapterSHA256':rec['adapterSHA256'] if rec else None,'campaignSHA256':sha(camp/'campaign.json'),'freshProcessReload':True,'checkpointClass':rec['evaluationClass'] if rec else 'BASE','checkpointUpdates':rec['checkpointUpdates'] if rec else 0,'checkpointTrainingSeconds':rec['checkpointTrainingSeconds'] if rec else 0,'inferenceSeconds':sum(times),'peakReservedMiB':torch.cuda.max_memory_reserved()/(1<<20),'raw':raw,'metrics':score(panel,pred)}
        save(out,result);print(json.dumps({k:v for k,v in result['metrics'].items() if k!='detail'}),flush=True)
if __name__=='__main__':main()
