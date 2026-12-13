"""M04-L2 two-stage model scorer for the V100 host (owner-admitted single
operation, dh-r57-m04-l2-owner-admission/v1). Serves the loopback HTTP bridge
consumed by execution/real/run-two-stage-real.mjs.

Ported line-for-line from the canonical r56 implementations that produced and
replayed the pinned assets (education-typed-route experiment.py, education-
evidence-paired experiment.py, panel.py enc/pack), keeping their exact system
prompts, chat template flags, 256-token cap, span-mean+last-token concat
representation divided by sqrt(2), LoRA math (train.make_lora), calibrated
margins and decision decode. Zero-B route inference for the typed-head arm
matches the historical infer() that zeroed adapter B before feature scoring.

Fail-closed verification before any weight is read:
  - bundle directory must contain EXACTLY the contract (1033e2be...) and the
    three pinned assets (typed_head 1c2ed325..., typed_lora e7c3b2c9...,
    evidence_lora 4bf2e741...); any extra or missing file aborts.
  - base package verified against its pinned source manifest (train.py
    verify_model, 3a66f0da... = the original MiniCPM5-2B the standalone18
    encoder is derived from by the proven truncate-at-load recipe; the recorded
    standalone18 encoder manifest 496a016b... stays metadata in the receipts).
  - shared V100 lease locks + GPU idle + SM70 checks as in every r56 run.

No training, no generation, no fit updates; logit scoring only."""
import argparse,contextlib,fcntl,json,math,pathlib,subprocess,sys,time
from http.server import BaseHTTPRequestHandler,HTTPServer

HERE=pathlib.Path(__file__).resolve().parent
GPU_TRAIN=HERE.parents[3]/'r56-inventory'/'gpu-train'  # execution/real -> m04-l2 -> r57-design -> decision-model
sys.path.insert(0,str(GPU_TRAIN))
from train import need,sha,verify_model,make_lora  # noqa: E402
# Pin the imported helper module itself: verify_model guards the base model,
# so train.py joins the fail-closed verification surface.
need(sha(GPU_TRAIN/'train.py')=='f0dc554fccedfc05b5eb22ff8d11a56bb7b9876db35759be4a8bdd7e6fb35b19','TRAIN_HELPER_PIN')

TYPED_MARGIN=0.0    # scope-proposal.json calibratedMargins.typed_head / .typed_lora
EVIDENCE_MARGIN=2.0 # scope-proposal.json calibratedMargins.evidence_lora
ASSET_SHA={
 'typed-head':'1c2ed325e21fb60ea923333cc1de05da758436619f58a6b4b7f97a9da092f4ba',
 'typed-lora':'e7c3b2c995dd3dac38a8d2f4c48e7017fa5fcb016ab36410159d1ebf21905907',
 'evidence':'4bf2e7410c2a07c36f9ffe0e32d52095240b979d9826e015b99de1e61cd7813e'}
CONTRACT_SHA='1033e2bea36d10da8c65c80c847cdbfe046a50d661c0d36da74b7bbc3ddb2333'
BASE_MANIFEST_SHA='3a66f0da302fb61c4b5d186c06fd474065e683ffd5adf79371dbb2b777021844'
TYPED_SYSTEM='Classify the requested tutoring assistance, not its answer.'
EVIDENCE_SYSTEM=('Assess whether the observed evidence is sufficient, missing, or contradictory; '
                 'if sufficient, decide whether competence is established. Do not generate content.')

S={'modelTurns':0,'inputTokens':0,'gpuMillis':0.0,'buildLoadUnloadAttempts':0,
   'adapterValueSwitches':0,'peakVramMiB':0.0}

def measure_gpu():
    import torch
    S['peakVramMiB']=max(S['peakVramMiB'],torch.cuda.max_memory_reserved()/(1<<20))

def main():
    import torch
    from transformers import AutoModelForCausalLM,AutoTokenizer
    from safetensors.torch import load_file
    ap=argparse.ArgumentParser()
    ap.add_argument('--bundle',required=True);ap.add_argument('--base',required=True)
    ap.add_argument('--host',default='127.0.0.1');ap.add_argument('--port',type=int,default=0)
    ap.add_argument('--arm',required=True,choices=['typed-head','typed-lora'])
    args=ap.parse_args()
    torch.manual_seed(56043);torch.set_num_threads(2)
    bundle=pathlib.Path(args.bundle);base=pathlib.Path(args.base)

    # ---- fail-closed verification -------------------------------------------------
    files={p.name:sha(p) for p in bundle.iterdir() if p.is_file()}
    need(any(h==CONTRACT_SHA for h in files.values()),'BUNDLE_CONTRACT_MISSING')
    roles={}
    for role,h in ASSET_SHA.items():
        hits=[n for n,x in files.items() if x==h];need(len(hits)==1,'ASSET_PIN:'+role);roles[role]=hits[0]
    need(len(files)==4,'BUNDLE_STRICT_LAYOUT:'+json.dumps(sorted(files)))
    need(int(subprocess.check_output(['nvidia-smi','--query-gpu=memory.used','--format=csv,noheader,nounits'],text=True).strip())<100,'GPU_BUSY')
    need(torch.cuda.get_device_capability(0)==(7,0),'SM70')
    locks=[]
    with contextlib.ExitStack() as es:
        for lk in [pathlib.Path.home()/'.cache/v100-shared-lease/lease.lock',
                   pathlib.Path.home()/'.cache/domain-harness/v100-smoke.lock']:
            f=es.enter_context(lk.open('a'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);locks.append(f)
        manifest=base.with_suffix('.manifest.json')
        verify_model(base,manifest,BASE_MANIFEST_SHA)
        need(sha(pathlib.Path(sys.prefix)/'requirements.lock')=='337c387916309f8273b2e4f2d6b6c7cd3d855fcb883e4912c659d39e42880ae2','ENV')

        # ---- encoder (standalone18 derivation, exact r56 recipe) ---------------------
        tok=AutoTokenizer.from_pretrained(base,local_files_only=True,trust_remote_code=False)
        m=AutoModelForCausalLM.from_pretrained(base,local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation='eager')
        need(m.config.model_type=='llama' and len(m.model.layers)==42,'ARCH')
        m.model.layers=torch.nn.ModuleList(list(m.model.layers)[:18]);m.config.num_hidden_layers=18
        m.requires_grad_(False);m.to('cuda').eval()
        need(sum(p.numel() for p in m.model.parameters())==1116809216,'STANDALONE18_PARAMS')  # encoder body, LM head excluded (concept-grounding receipt)
        pad=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id

        # ---- one wrapper set; role values swapped by copy (historical infer() mode) ---
        params={}
        for i in range(14,18):
            for name,b in list(m.model.layers[i].named_modules()):
                if name.split('.')[-1] not in ('gate_proj','up_proj','down_proj'):continue
                par,key=name.rsplit('.',1);z=make_lora(torch)(b,8);setattr(m.model.layers[i].get_submodule(par),key,z)
                for n in ('a','b'):params[f'{i}.{name}.{n}']=getattr(z,n)
        need(len(params)==24,'LAYOUT')
        S['buildLoadUnloadAttempts']=1  # wrapper attach

        d=m.config.hidden_size
        typed_head=torch.nn.Linear(2*d,7,device='cuda');evidence_head=torch.nn.Linear(2*d,5,device='cuda')
        typed={n:load_file(bundle/roles[n]) for n in ('typed-head','typed-lora')}
        ev=load_file(bundle/roles['evidence'])
        def head_of(store,out_features):
            w=store['head.weight'] if 'head.weight' in store else store['weight']
            b=store['head.bias'] if 'head.bias' in store else store['bias']
            need(tuple(w.shape)==(out_features,2*d) and tuple(b.shape)==(out_features,),'HEAD_SHAPE')
            return w,b
        tw,tb=head_of(typed[args.arm],7);typed_head.weight.data.copy_(tw);typed_head.bias.data.copy_(tb)
        ew,eb=head_of(ev,5);evidence_head.weight.data.copy_(ew);evidence_head.bias.data.copy_(eb)
        S['buildLoadUnloadAttempts']+=2  # typed asset install + evidence install
        S['peakVramMiB']=torch.cuda.max_memory_reserved()/(1<<20)

        def pack(texts,system):
            items=[]
            for text in texts:
                msg=[{'role':'system','content':system},{'role':'user','content':text}]
                rendered=tok.apply_chat_template(msg,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                ids=tok.apply_chat_template(msg,tokenize=True,add_generation_prompt=True,enable_thinking=False,return_dict=False)
                e=tok(rendered,add_special_tokens=False,return_offsets_mapping=True)
                need(e['input_ids']==ids and len(ids)<=256,'TOKEN')
                a=rendered.find(text);need(a>=0 and rendered.count(text)==1,'SPAN')
                ix=[i for i,(s,z) in enumerate(e['offset_mapping']) if s<z and s<a+len(text) and z>a]
                need(bool(ix),'SPAN');items.append((ids,ix));S['inputTokens']+=len(ids)
            lens=torch.tensor([len(q) for q,_ in items],device='cuda');w=int(lens.max())
            q=torch.tensor([v+[pad]*(w-len(v)) for v,_ in items],device='cuda')
            mask=(torch.arange(w,device='cuda')[None,:]<lens[:,None]).long()
            span=torch.zeros((len(items),w),device='cuda')
            for j,(_,ix) in enumerate(items):span[j,ix]=1./len(ix)
            return q,mask,lens,span
        def enc(p):
            q,mask,lens,span=p
            z=m.model(input_ids=q,attention_mask=mask,use_cache=False).last_hidden_state.float()
            a=torch.nn.functional.normalize(z[torch.arange(len(q),device='cuda'),lens-1],dim=1)
            b=torch.nn.functional.normalize((z*span[:,:,None]).sum(1),dim=1)
            return torch.cat((a,b),1)/math.sqrt(2)
        def score(text,system,head):
            t=time.monotonic()
            with torch.no_grad():z=head(enc(pack([text],system)))
            S['gpuMillis']+=(time.monotonic()-t)*1000.0;S['modelTurns']+=1;measure_gpu()
            need(bool(torch.isfinite(z).all()),'LOGITS');return z[0]

        # ---- role switching (value copy, historical infer() pattern) ------------------
        current={'role':None}
        def ensure_role(role):
            if current['role']==role:return
            if role=='route':
                if args.arm=='typed-head':
                    for k,v in params.items():
                        if k.endswith('.b'):v.data.zero_()  # historical infer(): zero adapter B
                else:
                    for k,v in params.items():v.data.copy_(typed['typed-lora'][k])
            else:
                for k,v in params.items():v.data.copy_(ev[k])
            current['role']=role;S['adapterValueSwitches']+=1

        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def _json(self,code,obj):
                body=json.dumps(obj).encode();self.send_response(code)
                self.send_header('content-type','application/json');self.send_header('content-length',str(len(body)))
                self.end_headers();self.wfile.write(body)
            def do_POST(self):
                n=int(self.headers.get('content-length','0'));req=json.loads(self.rfile.read(n) or b'{}')
                try:
                    if self.path=='/route':
                        need(isinstance(req.get('text'),str) and req['text'],'TEXT')
                        ensure_role('route');z=score(req['text'],TYPED_SYSTEM,typed_head)
                        v2,k2=z.topk(2);goal=int(k2[0])
                        if goal!=6 and float(v2[0]-v2[1])<TYPED_MARGIN:goal=6
                        self._json(200,{'goal':goal,'margin':TYPED_MARGIN})
                    elif self.path=='/decide':
                        need(isinstance(req.get('text'),str) and req['text'],'TEXT')
                        ensure_role('decide');z=score(req['text'],EVIDENCE_SYSTEM,evidence_head)
                        e=int(z[:3].argmax());q=int(z[3:].argmax());p=q if e==0 else e+1
                        if p==0 and min(float(z[0]-z[1:3].max()),float(z[3]-z[4]))<EVIDENCE_MARGIN:p=2
                        self._json(200,{'decision':int(p),'margin':EVIDENCE_MARGIN,
                                        'evidenceLogits':[float(x) for x in z[:3]],'masteryLogits':[float(x) for x in z[3:]]})
                    elif self.path=='/use-typed':
                        need(req.get('asset')==args.arm,'ARM_ASSET')
                        ensure_role('route')
                        self._json(200,{'switched':True,**{k:S[k] for k in ('buildLoadUnloadAttempts','adapterValueSwitches')}})
                    else:self._json(404,{'error':'no such endpoint'})
                except AssertionError as err:self._json(400,{'error':str(err)})
            def do_GET(self):
                if self.path=='/health':
                    self._json(200,{'status':'ok','arm':args.arm,'contractVerified':True,
                        'assets':roles,'baseManifestVerified':True,'standalone18Params':1116809216,
                        'margins':{'typed':TYPED_MARGIN,'evidence':EVIDENCE_MARGIN}})
                elif self.path=='/stats':self._json(200,S)
                else:self._json(404,{'error':'no such endpoint'})
        srv=HTTPServer((args.host,args.port),Handler)
        print('SCORER_READY '+json.dumps({'port':srv.server_address[1],'arm':args.arm,'assets':roles}),flush=True)
        try:srv.serve_forever()
        finally:
            for f in locks:f.close()

if __name__=='__main__':main()
