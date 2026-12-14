"""Layer-level activation recomputation without changing model eval semantics."""
import torch
from torch.utils.checkpoint import checkpoint
def install_activation_checkpoint(layers):
 originals=[]
 for layer in layers:
  original=layer.forward
  def make(fn):
   def wrapped(*args,**kwargs):
    if torch.is_grad_enabled():
     return checkpoint(fn,*args,use_reentrant=False,**kwargs)
    return fn(*args,**kwargs)
   return wrapped
  layer.forward=make(original)
  originals.append((layer,original))
 def remove():
  for layer,original in originals:layer.forward=original
 return remove
