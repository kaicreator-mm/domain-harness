"""Decision-only export of exact Olmicro backbone + one T0 head; strict reload parity."""
import importlib, importlib.util, json, pathlib, shutil, sys, time
import torch
from safetensors.torch import load_file, save_file
from tokenizers import Tokenizer

def main():
    base,train,head_dir,out=map(pathlib.Path,sys.argv[1:])
    spec=importlib.util.spec_from_file_location("typed_t0",pathlib.Path(__file__).with_name("test-olmicro-typed-conversion.py"))
    t0=importlib.util.module_from_spec(spec);spec.loader.exec_module(t0)
    base=base.resolve();t0.verify(base)
    receipt=json.loads((head_dir/"receipt.json").read_text());assert receipt["runnerSha256"]==t0.sha(pathlib.Path(spec.origin))
    assert t0.sha(train)==receipt["trainSha256"] and t0.sha(head_dir/"decision-head.safetensors")==receipt["headSha256"]
    assert not out.exists()
    torch.set_num_threads(2);start=time.monotonic();sys.path.insert(0,str(base.parent))
    mod=importlib.import_module(base.name+".modeling_olmicro")
    cfg=mod.OlmicroConfig.from_pretrained(base,local_files_only=True)
    cfg.use_cache=False
    lm=mod.OlmicroForCausalLM.from_pretrained(base,local_files_only=True,use_safetensors=True,dtype=torch.float32,attn_implementation="eager").eval()
    row=next(json.loads(x) for x in train.read_text().splitlines() if json.loads(x)["id"]==receipt["trainRowId"])
    tok=Tokenizer.from_file(str(base/"tokenizer.json"));keys=list(row["questions"]["choice"]["criteria"])
    ids={k:torch.tensor([tok.encode(t0.input_text(row,k),add_special_tokens=False).ids]) for k in keys}
    head=torch.nn.Linear(cfg.hidden_size,1);head.load_state_dict(load_file(str(head_dir/"decision-head.safetensors")),strict=True);head.eval()
    def scores(backbone,h):
        with torch.inference_mode():return torch.cat([h(backbone(input_ids=ids[k],use_cache=False).last_hidden_state[:,-1,:]) for k in keys]).flatten()
    before=scores(lm.model,head)
    weights=load_file(str(base/"model.safetensors"))
    assert set(weights)=={"model."+k for k in lm.model.state_dict()}|{"lm_head.weight"}
    backbone={k.removeprefix("model."):v for k,v in weights.items() if k.startswith("model.")}
    assert sum(v.numel() for v in backbone.values())==receipt["backboneParameters"]
    out.mkdir()
    save_file(backbone,str(out/"model.safetensors"),metadata={"format":"pt"})
    for f in ["configuration_olmicro.py","modeling_olmicro.py","tokenizer.json","tokenizer_config.json"]:
        shutil.copyfile(base/f,out/f)
    shutil.copyfile(head_dir/"decision-head.safetensors",out/"decision-head.safetensors")
    # Retain source config, with explicit architecture marker for decision-only artifact.
    raw=json.loads((base/"config.json").read_text());raw["architectures"]=["OlmicroModel"];raw["use_cache"]=False
    (out/"config.json").write_text(json.dumps(raw,indent=2)+"\n")
    del lm,weights,backbone
    local=mod.OlmicroModel.from_pretrained(out,local_files_only=True,use_safetensors=True,dtype=torch.float32,attn_implementation="eager",output_loading_info=True)
    model,info=local;assert not info.get("missing_keys") and not info.get("unexpected_keys") and not info.get("mismatched_keys"),info
    assert not hasattr(model,"lm_head")
    model.eval();newhead=torch.nn.Linear(cfg.hidden_size,1);newhead.load_state_dict(load_file(str(out/"decision-head.safetensors")),strict=True);newhead.eval()
    after=scores(model,newhead);assert torch.equal(before,after),(before,after)
    t0.verify(base)
    report={"schema":"dh-decision-only-export-mechanism/v1","status":"ACTUAL_EXPORT_STRICT_RELOAD_PASS_NOT_QUALIFIED","sourceRevision":receipt["baseRevision"],"sourceWeightSha256":receipt["sourcePins"]["model.safetensors"],"sourceT0ReceiptSha256":t0.sha(head_dir/"receipt.json"),"runnerSha256":t0.sha(pathlib.Path(__file__)),"trainRowId":row["id"],"originalParameters":receipt["fullParameters"],"decisionParameters":sum(p.numel() for p in model.parameters())+sum(p.numel() for p in newhead.parameters()),"originalWeightBytes":(base/"model.safetensors").stat().st_size,"exportWeightBytes":(out/"model.safetensors").stat().st_size+(out/"decision-head.safetensors").stat().st_size,"cpuScoreParityBitExact":True,"files":[{"path":f.name,"bytes":f.stat().st_size,"sha256":t0.sha(f)} for f in sorted(out.iterdir()) if f.is_file()],"seconds":time.monotonic()-start,"quality":"NOT_QUALIFIED","scope":"one actual T0 training row, exact source backbone, head-only adapted, export/reload mechanism not domain quality or production packaging"}
    (out/"export-receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
if __name__=="__main__":main()
