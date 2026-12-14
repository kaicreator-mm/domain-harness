"""Fixed centroid readout on existing train-only activations."""
import pathlib,json,hashlib,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(h/'adapt06-fit-train.json')=='2b1ec9213533fa0358ab8cab27054861733b16c38f379b9e0852f34f4e3b4ff0'
assert sha(d/'internal.bin')=='cf5c9f5ed859a10884653c455327320e2c8165c473202bdc8a90999e1007ec91'
assert sha(d/'capture.bin')=='fcf15507f45042fad2429e45bd4d92052e7703823450c9f5d639547a20960dc8'
rows=json.loads((h/'adapt06-fit-train.json').read_bytes())['rows'];y=np.array(['SOIU'.index(r['label']) for r in rows])
assert len(rows)==96 and np.bincount(y).tolist()==[24]*4
z=np.fromfile(d/'internal.bin',dtype='<f4').reshape(96,7,2048)
raw=np.memmap(d/'capture.bin',dtype='<f4',mode='r',shape=(96,2048+130560))
weights={}
for name,x in [('block29',z[:,4]),('final',raw[:,:2048])]:
 x=x.astype(np.float64);mu=x.mean(0);a=x-mu;a/=np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
 w=np.stack([a[y==k].mean(0) for k in range(4)]);w/=np.maximum(np.linalg.norm(w,axis=1,keepdims=True),1e-12)
 weights[name]={'center':mu.tolist(),'centroids':w.tolist()}
out.write_text(json.dumps({'schema':'dh-r55-adapt07-centroid-head/v1','trainSHA256':sha(h/'adapt06-fit-train.json'),'activationSHA256':sha(d/'internal.bin'),'labels':'SOIU','width':2048,'parametersPerHead':10240,'weights':weights,'qualification':'NOT_QUALIFIED'},separators=(',',':'))+'\n')
print('HEADS',sha(out),out.stat().st_size)
