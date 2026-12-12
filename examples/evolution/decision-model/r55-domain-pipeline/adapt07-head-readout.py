"""Portable research readout; no dependency on the base model runtime."""
import hashlib,json,pathlib
import numpy as np
class Readout:
 def __init__(self,path,expected_sha256,name):
  b=pathlib.Path(path).read_bytes()
  if hashlib.sha256(b).hexdigest()!=expected_sha256:raise ValueError('WEIGHT_HASH')
  a=json.loads(b)
  if a['schema']!='dh-r55-adapt07-centroid-head/v1' or a['labels']!='SOIU' or a['width']!=2048:raise ValueError('CONTRACT')
  if name not in ('block29','final'):raise ValueError('HEAD_NAME')
  w=a['weights'][name];self.mu=np.array(w['center'],dtype=np.float64);self.C=np.array(w['centroids'],dtype=np.float64)
  if self.mu.shape!=(2048,) or self.C.shape!=(4,2048) or not np.isfinite(self.mu).all() or not np.isfinite(self.C).all():raise ValueError('SHAPE_OR_FINITE')
  if not np.allclose(np.linalg.norm(self.C,axis=1),1,rtol=1e-8,atol=1e-8):raise ValueError('CENTROID_NORM')
 def scores(self,x):
  a=np.asarray(x,dtype=np.float64)
  if a.ndim!=2 or a.shape[1]!=2048 or len(a)==0 or not np.isfinite(a).all():raise ValueError('FEATURE_CONTRACT')
  z=a-self.mu
  norm=np.linalg.norm(z,axis=1,keepdims=True)
  if np.any(norm<=1e-12) or not np.isfinite(norm).all():raise ValueError('DEGENERATE_FEATURE')
  return (z/norm)@self.C.T
 def predict(self,x):
  return self.scores(x).argmax(axis=1)
