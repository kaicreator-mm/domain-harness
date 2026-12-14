from structured import STATES,decode,joint_nll
assert len(STATES)==64 and len(set(STATES))==64
assert decode([3,2,2,-1,-1,-1,-1])=={'ask':False,'focus':['availability','partial_quantity']}
assert decode([5,2,2,-1,-1,-1,-1])=={'ask':True,'focus':[]}
assert decode([-5,-1,-2,-3,-4,-5,-6])=={'ask':False,'focus':['availability']}
assert decode([0]*7)=={'ask':True,'focus':[]}
assert decode([float('nan')]*7) is None
if __name__=='__main__':
 import torch,math
 torch.set_num_threads(2)
 z=torch.zeros(2,7,requires_grad=True);y=torch.tensor([STATES[0],STATES[-1]],dtype=torch.float32)
 loss=joint_nll(torch,z,y);assert abs(float(loss)-math.log(64))<1e-6
 loss.backward();assert bool(torch.isfinite(z.grad).all()) and float(z.grad.abs().sum())>0
 for bad in (torch.zeros(2,7),torch.ones(2,7)):
  try:joint_nll(torch,z,bad)
  except ValueError:pass
  else:raise AssertionError('invalid label')
 print('COHERENT_NLL_CPU_GRADIENT_PASS')
