"""CPU mechanism regression; not a language model capability test."""
import unittest,torch
from torch import nn
from types import SimpleNamespace
from append_only_vocab import AppendOnlyVocabulary
class TestAppend(unittest.TestCase):
 def setUp(self):
  torch.manual_seed(3);e=nn.Embedding(7,4);w=nn.Linear(4,7,bias=False)
  for p in list(e.parameters())+list(w.parameters()):p.requires_grad_(False)
  self.lm=SimpleNamespace(model=SimpleNamespace(embed_tokens=e),lm_head=w)
  self.ad=AppendOnlyVocabulary(self.lm,5,[[0,2],[1,3]])
 def test_old_rows_and_logits(self):
  ids=torch.tensor([[1,4]]);h=self.ad.embeddings(self.lm,ids)
  self.assertTrue(torch.equal(h,self.lm.model.embed_tokens(ids)))
  self.assertTrue(torch.equal(self.ad.logits(self.lm,h)[...,:5],self.lm.lm_head(h)[...,:5]))
  self.assertEqual(self.ad.logits(self.lm,h).shape[-1],7)
 def test_new_ids_not_padding(self):
  h=self.ad.embeddings(self.lm,torch.tensor([[5,6]]))
  self.assertTrue(torch.equal(h[0],self.ad.input_rows))
  self.assertFalse(torch.equal(h[0],self.lm.model.embed_tokens.weight[5:]))
 def test_gradient_reload(self):
  old=[p.clone() for p in [self.lm.model.embed_tokens.weight,self.lm.lm_head.weight]]
  x=torch.tensor([[5,6,1]]);t=torch.tensor([6,5,1]);op=torch.optim.AdamW(self.ad.parameters(),lr=.001)
  loss=nn.functional.cross_entropy(self.ad.logits(self.lm,self.ad.embeddings(self.lm,x))[0],t);loss.backward()
  self.assertTrue(all(p.grad is not None and p.grad.abs().sum()>0 for p in self.ad.parameters()))
  op.step()
  new=AppendOnlyVocabulary(self.lm,5,[[0,2],[1,3]]);new.load_state_dict(self.ad.state_dict())
  self.assertTrue(torch.equal(new.logits(self.lm,new.embeddings(self.lm,x)),self.ad.logits(self.lm,self.ad.embeddings(self.lm,x))))
  self.assertTrue(all(torch.equal(a,b) and b.grad is None for a,b in zip(old,[self.lm.model.embed_tokens.weight,self.lm.lm_head.weight])))
 def test_reject_invalid_logical_ids(self):
  for i in (-1,7):
   with self.assertRaises(AssertionError):self.ad.embeddings(self.lm,torch.tensor([[i]]))
if __name__=="__main__":unittest.main()
