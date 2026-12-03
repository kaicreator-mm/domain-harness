"""Exploratory native inference on request-only payload. Never trains or sees labels."""
import sys,json,pathlib,time,hashlib,gc,torch
from laya import Agent
payload=json.load(sys.stdin)
assert isinstance(payload,list) and len(payload)==32
root=pathlib.Path(sys.argv[1])
results={}
for name,location in [('original',root/'model'),('r2',root/'contrast-pilot-r2'/'pilot-output')]:
    assert location.is_dir()
    model_hash=hashlib.sha256((location/'model.safetensors').read_bytes()).hexdigest()
    start=time.monotonic()
    agent=Agent(str(location),device='cuda',backend='eager',vegaml=False)
    rows=[]
    for item in payload:
        req=item['request']
        assert set(req)=={'state','questions'}
        assert set(req['questions'])=={'choice'}
        assert set(item)=={'id','request'}
        # Only the state and the question reach the actual inference API.
        t=time.monotonic()
        out=agent.predict_batch([req['state']],req['questions'],batch_size=1,max_len=512,head_max_len=192)
        torch.cuda.synchronize()
        assert len(out)==1
        rows.append({'id':item['id'],'output':out[0],'ms':round((time.monotonic()-t)*1000,3)})
    results[name]={'model_sha256':model_hash,'rows':rows,'seconds':time.monotonic()-start}
    del agent
    gc.collect()
    torch.cuda.empty_cache()
print('CONDITIONED_RESULT '+json.dumps({'status':'EXPLORATORY_NATIVE_INFERENCE_NOT_QUALIFIED','results':results},ensure_ascii=False,allow_nan=False),flush=True)
