"""Optional N1/L0 architecture adapter for native Laya DecisionModel.
No SDK dependency; no global monkey patch, no change to native checkpoint.
Experiments use bounded sequential layout and the exact existing native encoder/head.
"""
import json, hashlib, pathlib, types
import torch
from torch import nn
from torch.utils.checkpoint import checkpoint
import laya.train as native
from safetensors.torch import save_file, load_file

REVISION="dh-laya-architecture/v2"
def sha(path):
    h=hashlib.sha256()
    with pathlib.Path(path).open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

class TokenGramResidual(nn.Module):
    """Two identical-capacity controls: hash unigram position vs preceding 2/3 grams.
    Zero gate gives exact initial identity; nonzero projections/tables allow gate gradient.
    Hash only native visible token IDs, not reference labels; ignore padding and separators.
    """
    def __init__(self,hidden,kind,buckets=4096,dim=64,seed=110):
        super().__init__()
        assert kind in ("ngram","unigram-control")
        self.kind=kind;self.buckets=buckets;self.dim=dim
        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(seed)
            self.tables=nn.ModuleList([nn.Embedding(buckets,dim) for _ in range(2)])
            self.projection=nn.Linear(2*dim,hidden,bias=False)
            for t in self.tables:nn.init.normal_(t.weight,std=.02)
            nn.init.normal_(self.projection.weight,std=.02)
        self.gate=nn.Parameter(torch.zeros(()))
    def indices(self,ids,valid):
        # Explicit segment boundary: do not cross special tokens (CLS, SEP, MASK)
        # or padding. At first positions without an n-gram, the contribution is zero.
        assert ids.ndim==2 and ids.shape==valid.shape
        active=valid.bool()&(ids!=0)&(ids!=1)&(ids!=2)&(ids!=4)
        v1=torch.cat((torch.zeros_like(ids[:,:1]),ids[:,:-1]),dim=1)
        v2=torch.cat((torch.zeros_like(ids[:,:2]),ids[:,:-2]),dim=1) if ids.shape[1]>=2 else torch.zeros_like(ids)
        a1=torch.cat((torch.zeros_like(active[:,:1]),active[:,:-1]),dim=1)
        a2=torch.cat((torch.zeros_like(active[:,:2]),active[:,:-2]),dim=1) if ids.shape[1]>=2 else torch.zeros_like(active)
        m2=active&a1;m3=m2&a2
        if self.kind=="ngram":
            h2=(v1*1000003+ids*9176+17)%self.buckets
            h3=(v2*1000033+v1*1000003+ids*9176+31)%self.buckets
        else:
            # Both multipliers must be odd for a power-of-two table; the old
            # even multiplier restricted table 0 to only 512 of 4096 buckets.
            h2=(ids*9177+17)%self.buckets;h3=(ids*1000033+31)%self.buckets
        return [(h2,m2),(h3,m3)]
    def forward(self,ids,valid):
        h=[t(index)*mask.unsqueeze(-1).to(t.weight.dtype) for t,(index,mask) in zip(self.tables,self.indices(ids,valid))]
        return self.gate*self.projection(torch.cat(h,dim=-1))

def attach(model,kind="native",depth=1,seed=110):
    assert kind in ("native","ngram","unigram-control")
    assert depth in (1,2) and model.head is not None and len(model.head.layers)==2
    assert not hasattr(model,"dh_architecture")
    if kind!="native":model.add_module("dh_gram",TokenGramResidual(model.encoder.config.hidden_size,kind,seed=seed))
    model.dh_architecture={"schema":REVISION,"kind":kind,"depth":depth,"seed":seed,"loopLayer":1,"buckets":4096,"embeddingDim":64}
    # Preserve native behavior exactly at depth1/native; for N1 inject through
    # native embedding inputs, using encoder input embedding lookup (before norm).
    # For L0 repeat last native head block with same tensor storage, no copy.
    # Reuse the native scorer and action-confidence maths without alteration.
    if kind=="native" and depth==1:return model
    model.forward=types.MethodType(architecture_forward,model)
    return model

def architecture_forward(self,input_ids,attention_mask,marker_pos,marker_mask,qtype,detach_encoder=False,position_ids=None,option_ids=None):
    assert position_ids is None and option_ids is None,"ARCH_SEQUENTIAL_ONLY"
    arch=self.dh_architecture
    if arch["kind"]=="native":
        h=self.encoder(input_ids=input_ids,attention_mask=attention_mask).last_hidden_state
    else:
        # ModernBERT get_input_embeddings() is the raw token embedding; supplying
        # inputs_embeds still applies the ordinary embedding norm and dropout.
        embeddings=self.encoder.get_input_embeddings()(input_ids)
        h=self.encoder(inputs_embeds=embeddings+self.dh_gram(input_ids,attention_mask),attention_mask=attention_mask).last_hidden_state
    if detach_encoder:h=h.detach()
    h=h+self.type_emb(qtype)[:,None,:]
    pad=~attention_mask.bool()
    def apply(layer,value):
        if self.head_checkpointing and self.training and torch.is_grad_enabled():
            return checkpoint(layer,value,src_key_padding_mask=pad,use_reentrant=False)
        return layer(value,src_key_padding_mask=pad)
    h=apply(self.head.layers[0],h)
    for _ in range(arch["depth"]):h=apply(self.head.layers[1],h)
    idx=marker_pos.clamp(min=0)[:,:,None].expand(-1,-1,h.size(-1))
    logits=self.scorer(torch.gather(h,1,idx)).squeeze(-1).float().masked_fill(~marker_mask,-1e4)
    p=torch.softmax(logits.detach(),-1)
    k=marker_mask.sum(-1).clamp(min=2).float()
    ent=-(p*torch.log(p.clamp_min(1e-9))).sum(-1)/torch.log(k)
    top2=p.topk(2,-1).values if p.size(-1)>=2 else torch.cat([p.topk(1,-1).values,torch.zeros_like(p[:,:1])],-1)
    feats=torch.stack([top2[:,0],top2[:,0]-top2[:,1],ent,k/255.0],-1)
    act_input=torch.cat([h[:,0].float(),feats],-1)
    # Only supported experiment training/inference is FP32, no autocast.
    act_logits=self.act_head(act_input.to(self.act_head[0].weight.dtype))
    return logits,act_logits

def save_adapter(model,base_dir,out):
    """Development adapter asset: strict full FP32 state, explicit architecture.
    Base checkpoint remains untouched. Existing native loader must NOT consume this
    artifact as a native checkpoint; use load_adapter with exact base identity."""
    out=pathlib.Path(out);out.mkdir(parents=False,exist_ok=False)
    base_dir=pathlib.Path(base_dir)
    native_files={str(p.relative_to(base_dir)):sha(p) for p in sorted(base_dir.rglob("*")) if p.is_file() and ".cache" not in p.relative_to(base_dir).parts}
    manifest={"schema":REVISION,"architecture":model.dh_architecture,"baseFiles":native_files,"adapterSha256":sha(__file__),"dtype":"float32"}
    # Small sidecar for mechanism test and frozen-base experiments. Full trained
    # checkpoints can use a later explicit full-state format; never omit changed base weights.
    native_weights=load_file(str(base_dir/"model.safetensors"),device="cpu")
    state=model.state_dict();changed={}
    assert set(native_weights).issubset(state)
    for key,value in state.items():
        v=value.detach().float().cpu().contiguous()
        if key not in native_weights or not torch.equal(v,native_weights[key].float()):
            changed[key]=v
    manifest["changedKeys"]=sorted(changed)
    # safetensors supports empty maps for parameter-free depth configuration.
    save_file(changed,str(out/"delta.safetensors"))
    manifest["deltaSha256"]=sha(out/"delta.safetensors")
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True)+"\n")
    return manifest

def load_adapter(base_dir,out):
    base_dir=pathlib.Path(base_dir);out=pathlib.Path(out)
    manifest=json.loads((out/"manifest.json").read_text())
    assert manifest["schema"]==REVISION and manifest["dtype"]=="float32" and manifest["adapterSha256"]==sha(__file__)
    assert manifest["baseFiles"]=={str(p.relative_to(base_dir)):sha(p) for p in sorted(base_dir.rglob("*")) if p.is_file() and ".cache" not in p.relative_to(base_dir).parts}
    assert manifest["deltaSha256"]==sha(out/"delta.safetensors")
    arch=manifest["architecture"];model,tok,cfg=native.load_checkpoint(str(base_dir));attach(model,arch["kind"],arch["depth"],arch["seed"])
    assert model.dh_architecture==arch
    changes=load_file(str(out/"delta.safetensors"),device="cpu")
    assert sorted(changes)==manifest["changedKeys"]
    state=model.state_dict()
    assert set(changes).issubset(state)
    assert set(k for k in state if k.startswith("dh_gram."))<=set(changes)
    for k,v in changes.items():
        assert v.shape==state[k].shape and torch.isfinite(v).all()
        state[k]=v
    model.load_state_dict(state,strict=True)
    return model,tok,cfg
