"""T0 on exact Olmicro base: D1 candidate score mechanism, no quality claim."""
import argparse, hashlib, importlib, json, pathlib, sys, time, math
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file, load_file

def sha(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()
PINS={"config.json":"1900e8c4d0650adc1a522f3f1267f33dc3bab0c1dd3bd35e8d8e967861593b45","configuration_olmicro.py":"c02d1b5b3c9981464e3e35fe146f297cbf43be3c5406fa7858d645e648bac966","modeling_olmicro.py":"52ca5783cbb2e2d0889dc0b09ab3629d83df81fb70b0f0da3d207f28112a06b1","model.safetensors":"bb77306893c698ce69e17d66c6eb855da8766147bf6ecff74f2b5afdbe31ff9d","tokenizer.json":"18e309ad7f9c60037eaf26aca401a96128187cad2bdfa01a508dca7526bf6300","tokenizer_config.json":"61ee5d6512841da94f3a8efbea2865d9436d414efaabe900a389741ab2b2537a"}
def verify(base):
    assert all(sha(base/f)==h for f,h in PINS.items()),"BASE_SOURCE_CHANGED"
def input_text(row,k):
    state=json.loads(row["state"]);criteria=row["questions"]["choice"]["criteria"]
    return "Decision goal: "+state["goal"]+"\nDecision-time context: "+json.dumps(state["context"],ensure_ascii=False,separators=(",",":"))+"\nCandidate definition: "+criteria[k]+"\nDecision score:"
def main():
    a=argparse.ArgumentParser()
    for p in ("base","train","output"):a.add_argument("--"+p,type=pathlib.Path,required=True)
    a.add_argument("--device",choices=["cuda","cpu"],required=True);args=a.parse_args()
    assert sha(args.train)=="609d40c9bcaeade0d3ff0c65b04c5ee733438676d9f772759a96a62d89a31d0c"
    verify(args.base);assert not args.output.exists()
    torch.set_num_threads(2);torch.manual_seed(110)
    # Import only local pinned source via namespace package, no hub dynamic loader.
    base=args.base.resolve();sys.path.insert(0,str(base.parent))
    mod=importlib.import_module(base.name+".modeling_olmicro")
    assert pathlib.Path(mod.__file__).resolve()==(base/"modeling_olmicro.py").resolve()
    t=time.monotonic()
    lm,info=mod.OlmicroForCausalLM.from_pretrained(base,local_files_only=True,use_safetensors=True,dtype=torch.float32,attn_implementation="eager",output_loading_info=True)
    assert not info.get("missing_keys") and not info.get("unexpected_keys") and not info.get("mismatched_keys"),info
    lm=lm.to(args.device).eval();lm.config.use_cache=False
    tok=Tokenizer.from_file(str(base/"tokenizer.json"))
    rows=[json.loads(x) for x in args.train.read_text().splitlines()]
    assert len(rows)==126
    lengths=lambda r:[len(tok.encode(input_text(r,k),add_special_tokens=False).ids) for k in r["questions"]["choice"]["criteria"]]
    row=min((r for r in rows if r["expected"]["choice"]=="abstain"),key=lambda r:max(lengths(r)))
    keys=list(row["questions"]["choice"]["criteria"]);assert len(keys)==3
    ids={k:torch.tensor([tok.encode(input_text(row,k),add_special_tokens=False).ids],device=args.device) for k in keys}
    assert max(x.shape[1] for x in ids.values())<=256
    backbone=lm.model
    nfull=sum(p.numel() for p in lm.parameters());nb=sum(p.numel() for p in backbone.parameters())
    assert nfull==275493760
    for p in backbone.parameters():p.requires_grad_(False)
    head=torch.nn.Linear(lm.config.hidden_size,1).to(args.device)
    def features(order):
        return torch.cat([backbone(input_ids=ids[k],use_cache=False).last_hidden_state[:,-1,:] for k in order])
    with torch.no_grad():
        h=features(keys);hr=features(keys[::-1]);assert torch.isfinite(h).all()
        assert torch.allclose(h,hr.flip(0),atol=1e-6,rtol=1e-5)
        # Compare native LM path to direct backbone + native head on same last state.
        k=keys[0];native=lm(input_ids=ids[k],use_cache=False,logits_to_keep=1).logits
        reconstructed=lm.lm_head(h[0:1,None,:])
        assert torch.allclose(native,reconstructed,atol=2e-5,rtol=1e-5)
    head_before=head.weight.detach().clone()
    target=torch.tensor([keys.index(row["expected"]["choice"])],device=args.device)
    loss=torch.nn.functional.cross_entropy(head(h).T,target);loss.backward()
    assert head.weight.grad is not None and torch.isfinite(head.weight.grad).all() and head.weight.grad.abs().sum()>0
    opt=torch.optim.SGD(head.parameters(),lr=.01);opt.step();opt.zero_grad(set_to_none=True)
    assert not torch.equal(head_before,head.weight)
    # Prove partial backbone tuning gradient reaches final norm, without updating base.
    for p in backbone.norm.parameters():p.requires_grad_(True)
    g=features(keys);loss2=torch.nn.functional.cross_entropy(head(g).T,target);loss2.backward()
    assert all(p.grad is not None and torch.isfinite(p.grad).all() and p.grad.abs().sum()>0 for p in backbone.norm.parameters())
    args.output.mkdir()
    path=args.output/"decision-head.safetensors";save_file({k:v.detach().cpu().contiguous() for k,v in head.state_dict().items()},str(path))
    reload=torch.nn.Linear(lm.config.hidden_size,1).to(args.device)
    reload.load_state_dict(load_file(str(path)),strict=True)
    with torch.no_grad():
        score=head(h).flatten();again=reload(h).flatten()
        rev=reload(hr).flatten().flip(0);assert torch.equal(score,again) and torch.allclose(score,rev,atol=1e-6,rtol=1e-5)
    verify(base)
    out={"schema":"dh-typed-foundation-t0/v1","status":"ACTUAL_D1_MECHANISM_PASS_NOT_QUALIFIED","baseRevision":"04437a6ce781aa9fbd3063f74d372cf7e1999c06","sourcePins":PINS,"runnerSha256":sha(pathlib.Path(__file__)),"trainSha256":sha(args.train),"trainRowId":row["id"],"device":args.device,"fullParameters":nfull,"backboneParameters":nb,"untiedOutputParameters":nfull-nb,"headParameters":sum(p.numel() for p in head.parameters()),"partialBackboneGradientParameters":sum(p.numel() for p in backbone.norm.parameters()),"candidateTokens":{k:int(x.shape[1]) for k,x in ids.items()},"lossBeforeUpdate":float(loss.detach()),"lossAfterUpdate":float(loss2.detach()),"actualHeadUpdates":1,"actualBackboneUpdates":0,"nativeLMReadoutParity":True,"candidateOrderParity":True,"headStrictReload":True,"headSha256":sha(path),"memory":None if args.device=="cpu" else {"allocated":torch.cuda.max_memory_allocated(),"reserved":torch.cuda.max_memory_reserved()},"seconds":time.monotonic()-t,"scope":"one sealed train row, partial norm gradient and head-only update/reload; not full model training or language/decision quality","quality":"NOT_QUALIFIED"}
    (args.output/"receipt.json").write_text(json.dumps(out,indent=2)+"\n");print(json.dumps(out),flush=True)
if __name__=="__main__":main()
