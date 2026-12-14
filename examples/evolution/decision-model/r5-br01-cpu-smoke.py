"""BR01 synthetic dependency/API smoke only; no task data, heldout or qualification."""
import json, time, warnings
import numpy as np
import sklearn, catboost, torch, scipy
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.neural_network import MLPClassifier
from scipy.optimize import linear_sum_assignment
from catboost import CatBoostClassifier
warnings.filterwarnings('ignore')
torch.set_num_threads(1)
torch.manual_seed(42)
rng=np.random.default_rng(42)
X=rng.normal(size=(128,6))
y=(X[:,0]+X[:,1]*X[:,2]>0).astype(int)
rows=[]
for name,m in [('logistic',LogisticRegression(max_iter=200)),('hist_gbdt',HistGradientBoostingClassifier(max_iter=20,random_state=42)),('mlp',MLPClassifier(hidden_layer_sizes=(8,),max_iter=100,random_state=42)),('catboost',CatBoostClassifier(iterations=20,depth=3,thread_count=1,verbose=False,allow_writing_files=False,random_seed=42))]:
    t=time.perf_counter()
    m.fit(X,y)
    p=m.predict_proba(X[:8])
    rows.append(dict(name=name,finite=bool(np.isfinite(p).all()),shape=list(p.shape),elapsed_s=round(time.perf_counter()-t,4)))
phi=torch.nn.Sequential(torch.nn.Linear(6,8),torch.nn.ReLU())
rho=torch.nn.Linear(8,1)
v=torch.tensor(X[:5],dtype=torch.float32)
a=rho(phi(v).sum(0))
b=rho(phi(v[[3,1,4,0,2]]).sum(0))
cost=np.array([[3,1,9],[2,4,5],[6,7,2]])
i,k=linear_sum_assignment(cost)
out=dict(scope='synthetic API smoke only',seed=42,n=128,versions={'numpy':np.__version__,'sklearn':sklearn.__version__,'catboost':catboost.__version__,'torch':torch.__version__,'scipy':scipy.__version__},models=rows,deep_sets_permutation_abs=float(abs(a-b).detach()),scipy_assignment_cost=int(cost[i,k].sum()),scipy_assignment=list(map(int,k)),all_finite=all(r['finite'] for r in rows))
print(json.dumps(out,indent=2))
assert out['all_finite'] and out['deep_sets_permutation_abs'] < 1e-5 and out['scipy_assignment_cost']==5
