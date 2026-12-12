"""Logical append-only vocabulary; frozen physical base rows, separate FP32 trainable rows."""
import torch
from torch import nn
class AppendOnlyVocabulary(nn.Module):
 def __init__(self,lm,old_logical,old_id_groups):
  super().__init__()
  e=lm.model.embed_tokens.weight;w=lm.lm_head.weight
  assert e.ndim==2 and e.shape==w.shape and e.data_ptr()!=w.data_ptr()
  assert not e.requires_grad and not w.requires_grad and 0<old_logical<=e.shape[0]
  assert old_id_groups and all(g and all(0<=i<old_logical for i in g) for g in old_id_groups)
  self.old=old_logical;self.added=len(old_id_groups)
  self.input_rows=nn.Parameter(torch.stack([e[g].float().mean(0) for g in old_id_groups]).detach())
  self.output_rows=nn.Parameter(torch.stack([w[g].float().mean(0) for g in old_id_groups]).detach())
 def embeddings(self,lm,ids):
  assert ids.dtype==torch.long and bool(((ids>=0)&(ids<self.old+self.added)).all())
  is_new=ids>=self.old
  base=lm.model.embed_tokens(ids.masked_fill(is_new,0))
  new=self.input_rows[(ids-self.old).clamp(0,self.added-1)].to(base.dtype)
  return torch.where(is_new.unsqueeze(-1),new,base)
 def logits(self,lm,h):
  base=lm.lm_head(h)[...,:self.old].float()
  extra=torch.nn.functional.linear(h.float(),self.output_rows)
  return torch.cat((base,extra),dim=-1)
 def trainable(self):
  return {"vocab."+k:v for k,v in self.named_parameters()}
