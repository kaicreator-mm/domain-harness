"""Reusable frozen linear LoRA, no model-specific training logic."""
import math
import torch
from torch import nn
class FrozenLoRA(nn.Module):
 def __init__(self,base,rank=8):
  super().__init__();assert isinstance(base,nn.Linear) and not any(p.requires_grad for p in base.parameters())
  self.base=base;self.a=nn.Linear(base.in_features,rank,bias=False,device=base.weight.device,dtype=torch.float32);self.b=nn.Linear(rank,base.out_features,bias=False,device=base.weight.device,dtype=torch.float32)
  nn.init.kaiming_uniform_(self.a.weight,a=math.sqrt(5));nn.init.zeros_(self.b.weight)
 def forward(self,x):return self.base(x)+self.b(self.a(x.float())).to(x.dtype)
def install(lm,layer,rank=8):
 assert not any(p.requires_grad for p in lm.parameters());mlp=lm.model.layers[layer].mlp
 for n in ("gate_proj","up_proj","down_proj"):setattr(mlp,n,FrozenLoRA(getattr(mlp,n),rank))
 return {n:p for n,p in lm.named_parameters() if p.requires_grad}
def restore(params,state):
 assert set(params)==set(state)
 with torch.no_grad():
  for k,p in params.items():
   assert p.shape==state[k].shape and p.dtype==state[k].dtype and torch.isfinite(state[k]).all();p.copy_(state[k].to(p.device))
