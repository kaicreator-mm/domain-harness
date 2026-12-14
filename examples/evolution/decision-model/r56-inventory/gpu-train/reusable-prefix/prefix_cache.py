"""Exact frozen-prefix activation reuse for Llama-like research adapters.

The model must have been admitted by the caller. No dispatch or data authority.
Cache lifetime is a single model and fixed, ordered input batch layout.
"""
import hashlib
from contextlib import contextmanager
import torch

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def fingerprint(tensors):
    h=hashlib.sha256()
    for name,t in tensors:
        x=t.detach().cpu().contiguous()
        h.update(str((name,str(x.dtype),tuple(x.shape))).encode())
        h.update(x.view(torch.uint8).numpy().tobytes())
    return h.hexdigest()

class FrozenPrefix:
    def __init__(self, backbone, cut, byte_cap):
        self.model=backbone
        self.layers=backbone.layers
        self.depth=backbone.config.num_hidden_layers
        require(self.depth==len(self.layers) and 0<cut<self.depth,'LAYOUT')
        require(type(byte_cap) is int and byte_cap>0,'BUDGET')
        self.cut=cut
        self.suffix=torch.nn.ModuleList(list(self.layers)[cut:])
        self.byte_cap=byte_cap
        self.bytes=0
        self.cache={}
        self.versions=self._versions()
        self.sealed=False
        self.closed=False
        self._guard()

    def _frozen(self):
        return list(self.model.embed_tokens.parameters())+[
            p for l in self.layers[:self.cut] for p in l.parameters()
        ]+list(self.model.rotary_emb.parameters())+list(self.model.rotary_emb.buffers())

    def _versions(self):
        return [(id(p),p._version) for p in self._frozen()]

    def _guard(self):
        require(not self.closed,'CLOSED')
        require(not self.model.training,'EVAL_BACKBONE_REQUIRED')
        require(self.model.layers is self.layers and self.model.config.num_hidden_layers==self.depth,'MODEL_LAYOUT_DRIFT')
        require(all(not p.requires_grad for p in self._frozen()),'PREFIX_NOT_FROZEN')
        require(self.versions==self._versions(),'PREFIX_MUTATED')

    @contextmanager
    def _suffix_only(self):
        self._guard()
        self.model.layers=self.suffix
        self.model.config.num_hidden_layers=len(self.suffix)
        try:
            yield
        finally:
            self.model.layers=self.layers
            self.model.config.num_hidden_layers=self.depth

    def _inputs(self, ids, mask, pos):
        require(ids.ndim==2 and ids.shape==mask.shape==pos.shape,'INPUT_SHAPE')
        require(ids.dtype==pos.dtype==torch.long and ids.device==mask.device==pos.device,'INPUT_DTYPE_DEVICE')
        return fingerprint((('ids',ids),('mask',mask),('pos',pos)))

    def capture(self,key,ids,mask,pos):
        self._guard()
        require(not self.sealed and key not in self.cache,'CACHE_STATE')
        digest=self._inputs(ids,mask,pos)
        slot=[]
        def hook(module,args,kwargs):
            require(len(args)==1 and not slot,'HOOK_LAYOUT')
            slot.append(args[0].detach().cpu().contiguous().clone())
        handle=self.layers[self.cut].register_forward_pre_hook(hook,with_kwargs=True)
        try:
            with torch.no_grad():
                ref=self.model(input_ids=ids,attention_mask=mask,position_ids=pos,use_cache=False).last_hidden_state
        finally:
            handle.remove()
        require(len(slot)==1,'MISSING_CAPTURE')
        x=slot.pop()
        require(x.shape[:2]==ids.shape and bool(torch.isfinite(x).all()),'ACTIVATION')
        n=x.numel()*x.element_size()
        require(self.bytes+n<=self.byte_cap,'CACHE_BUDGET')
        self.cache[key]=(digest,x)
        self.bytes+=n
        try:
            with torch.no_grad():
                out=self.forward(key,ids,mask,pos,check_only=True)
            require(torch.equal(out,ref),'INITIAL_FORWARD_PARITY')
        except BaseException:
            del self.cache[key]
            self.bytes-=n
            raise
        return ref

    def seal(self):
        self._guard()
        require(not self.sealed and bool(self.cache),'EMPTY_OR_SEALED')
        self.sealed=True

    def forward(self,key,ids,mask,pos,check_only=False):
        self._guard()
        require((self.sealed or check_only) and key in self.cache,'CACHE_UNAVAILABLE')
        digest,x=self.cache[key]
        require(digest==self._inputs(ids,mask,pos),'BATCH_DRIFT')
        with self._suffix_only():
            return self.model(inputs_embeds=x.to(ids.device),attention_mask=mask,position_ids=pos,use_cache=False).last_hidden_state

    def close(self):
        self.cache.clear()
        self.bytes=0
        self.closed=True
