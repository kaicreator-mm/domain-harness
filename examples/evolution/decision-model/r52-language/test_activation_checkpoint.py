import unittest,torch
from torch import nn
from activation_checkpoint import install_activation_checkpoint
class CheckpointTests(unittest.TestCase):
 def test_frozen_layer_input_and_trainable_gradient_parity(self):
  torch.manual_seed(135)
  base=nn.Sequential(nn.Linear(5,7),nn.GELU(),nn.Linear(7,5),nn.Dropout(.5)).eval()
  for p in base.parameters():p.requires_grad_(False)
  last=nn.Linear(5,3).eval();x=torch.randn(2,5,requires_grad=True)
  def run():
   last.zero_grad(set_to_none=True);x.grad=None
   y=last(base(x));y.square().sum().backward()
   return y.detach().clone(),x.grad.clone(),last.weight.grad.clone()
  a=run();remove=install_activation_checkpoint([base,last]);b=run()
  for x1,x2 in zip(a,b):torch.testing.assert_close(x1,x2,rtol=0,atol=0)
  self.assertTrue(all(not m.training for m in base.modules()))
  self.assertTrue(all(p.grad is None for p in base.parameters()))
  with torch.no_grad():torch.testing.assert_close(last(base(x)),b[0],rtol=0,atol=0)
  remove()
  for x1,x2 in zip(a,run()):torch.testing.assert_close(x1,x2,rtol=0,atol=0)
if __name__=="__main__":unittest.main()
