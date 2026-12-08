"""Native technical trace audit. Read-only; never launches a server or acquires GPU.
Historical trace replay is not a new runtime pass or an execution authorization.
"""
import hashlib
import json
import math
import pathlib
import re

def require(ok,reason):
    if not ok: raise ValueError(reason)

def sha(raw): return hashlib.sha256(raw).hexdigest()

def read_json(path): return json.loads(path.read_bytes())

def native_flags(server, model, port, alias):
    require(type(port)==int and 0<port<65536,"PORT")
    return [str(server),"-m",str(model),"--host","127.0.0.1","--port",str(port),"--alias",alias,"--no-ui",
            "--device","CUDA0","--split-mode","none","--gpu-layers","all","--fit","off","--load-mode","none",
            "--lazy-mode","off","--override-tensor",r"^token_embd\.weight$=CUDA0","--no-host",
            "--ctx-size","4096","--parallel","1","--cache-type-k","f16","--cache-type-v","f16",
            "--flash-attn","off","--no-context-shift","--reasoning","off","--threads","4","--log-verbosity","4"]

def verify_args(args,model,server):
    require(isinstance(args,list) and all(isinstance(x,str) for x in args),"ARGS")
    require(args.count("--port")==args.count("--alias")==1,"ARGS_IDENTITY")
    try:
        port=int(args[args.index("--port")+1]);alias=args[args.index("--alias")+1]
    except (ValueError,IndexError): raise ValueError("ARGS_IDENTITY")
    require(args==native_flags(server,model,port,alias),"ARGS_POLICY_DRIFT")

def analyze_log(text,block_count,tensor_bytes):
    layers=re.findall(r"offloaded\s+(\d+)/(\d+)\s+layers to GPU",text)
    expect=(str(block_count+1),str(block_count+1))
    require(layers and all(x==expect for x in layers),"LAYER_RESIDENCY")
    def buffers(kind):
        rows=[(n,float(v)) for n,v in re.findall(r"(\S+)\s+"+kind+r" buffer size\s*=\s*([\d.]+)\s*MiB",text)]
        require(rows and all(math.isfinite(v) and v>=0 for _,v in rows),"MISSING_"+kind)
        return rows
    weights=buffers("model");kv=buffers("KV");compute=buffers("compute")
    require(all(n=="CUDA0" or v==0 for n,v in weights),"HOST_WEIGHTS")
    require(all(n=="CUDA0" or v==0 for n,v in kv),"HOST_KV")
    gpu=sum(v for n,v in weights if n=="CUDA0")
    require(gpu*1048576>=tensor_bytes*.99,"WEIGHT_CENSUS")
    require(any(n=="CUDA0" and v>0 for n,v in kv),"KV_RESIDENCY")
    require(any(n=="CUDA0" and v>0 for n,v in compute),"GPU_COMPUTE_BUFFER")
    ctx=re.findall(r"llama_context:\s*n_ctx\s*=\s*(\d+)",text)
    par=re.findall(r"llama_context:\s*n_seq_max\s*=\s*(\d+)",text)
    require(ctx and set(ctx)=={"4096"} and par and set(par)=={"1"},"CONTEXT_CONCURRENCY")
    return {"offloadedLayers":layers,"modelBuffersMiB":weights,"kvBuffersMiB":kv,"computeBuffersMiB":compute,"gpuModelMiB":gpu,"context":4096,"parallel":1}

def audit_historical(root,receipt,model,inv,server):
    root=pathlib.Path(root)
    require(receipt["modelSha256"]==model["gguf"]["sha256"],"MODEL_PIN")
    require(inv["fileBytes"]==model["gguf"]["bytes"],"MODEL_SIZE")
    require(receipt["context"]==4096 and receipt["parallel"]==1,"RECEIPT_CONTEXT")
    require(receipt["status"]=="TECH_PASS" and receipt["error"] is None,"RECEIPT_STATUS")
    require(len(receipt["probes"])==2 and [p["index"] for p in receipt["probes"]]==[1,2],"PROBE_SET")
    raw_gpu=(root/"gpu.csv").read_bytes()
    require(sha(raw_gpu)==receipt["gpuCsvSha256"],"GPU_TRACE_HASH")
    samples=[int(x) for x in raw_gpu.decode().splitlines() if x.strip()]
    require(len(samples)==receipt["gpuSamples"] and len(samples)>5 and all(0<=x<=16384 for x in samples),"GPU_SAMPLES")
    require(max(samples)==receipt["peakMiB"],"PEAK")
    initial=receipt["initial"]
    require("V100" in initial["name"] and initial["usedMiB"]<100 and initial["totalMiB"]==16384,"DEVICE")
    margin=min(initial["totalMiB"]-max(samples),initial["freeMiB"]-max(0,max(samples)-initial["usedMiB"]))
    require(margin==receipt["headroomMiB"] and margin>=1024,"HEADROOM")
    rows=[]
    for p in receipt["probes"]:
        i=p["index"]
        log=(root/f"server-{i}.log").read_bytes()
        probe=(root/f"probe-{i}.json").read_bytes()
        require(sha(log)==p["logSha256"] and sha(probe)==p["probeSha256"],"PROBE_HASH")
        verify_args(read_json(root/f"args-{i}.json"),model["path"],server)
        audit=analyze_log(log.decode(),inv["metadata"][inv["architecture"]+".block_count"],inv["tensorBytes"])
        for k in ("offloadedLayers","modelBuffersMiB","kvBuffersMiB","gpuModelMiB"):
            require(json.dumps(audit[k])==json.dumps(p["residency"][k]),"RESIDENCY_RECEIPT_DRIFT:"+k)
        response=json.loads(probe)["response"];u=response["usage"]
        require(u==p["usage"] and response["timings"]==p["timings"],"PROBE_RECEIPT_DRIFT")
        a,b=u["prompt_tokens"],u["completion_tokens"]
        require(type(a)==type(b)==int and 0<a and 0<b<=64 and a+b<=4096,"TOKEN_BUDGET")
        require(i!=2 or a>=2048,"LONG_CONTEXT")
        require(bool(response["choices"][0]["message"]["content"].strip()),"EMPTY_GENERATION")
        rows.append({"index":i,"trace":audit,"promptTokens":a,"completionTokens":b,"logSha256":sha(log),"probeSha256":sha(probe)})
    return {"status":"HISTORICAL_RAW_TRACE_REPLAY_PASS","scope":"READ_ONLY_HISTORICAL_NOT_NEW_RUN",
            "probes":rows,"samples":len(samples),"peakMiB":max(samples),"headroomMiB":margin,
            "limitations":["Historical shutdown/lease proof not recreated by replay.","Not a new model execution or business qualification."],
            "newGPU":"NOT_RUN","qualification":"NOT_QUALIFIED"}

def self_test():
    s="""load_tensors: offloaded 43/43 layers to GPU
load_tensors: CUDA0 model buffer size = 1485.00 MiB
llama_context: n_seq_max = 1
llama_context: n_ctx = 4096
llama_kv_cache: CUDA0 KV buffer size = 168.00 MiB
sched_reserve: CUDA0 compute buffer size = 100.00 MiB
"""
    checks=[]
    def valid(name,ok):
        require(ok,name);checks.append(name)
    def fail(name,fn,reason):
        try:fn()
        except ValueError as e:valid(name,str(e)==reason)
        else:raise ValueError(name)
    valid("43 layer trace",analyze_log(s,42,1556172800)["context"]==4096)
    for label,old,new,reason in [
        ("wrong layers","43/43","42/43","LAYER_RESIDENCY"),
        ("host model","CUDA0 model","CPU model","HOST_WEIGHTS"),
        ("host kv","CUDA0 KV","CPU KV","HOST_KV"),
        ("tiny GPU census","1485.00","1.0","WEIGHT_CENSUS"),
        ("missing compute","compute buffer","other buffer","MISSING_compute"),
        ("context drift","4096","2048","CONTEXT_CONCURRENCY"),
        ("concurrency drift","n_seq_max = 1","n_seq_max = 2","CONTEXT_CONCURRENCY")]:
        fail(label,lambda:analyze_log(s.replace(old,new),42,1556172800),reason)
    args=native_flags("/server","/model",1234,"neutral")
    verify_args(args,"/model","/server");valid("strict flags",True)
    fail("offload drift",lambda:verify_args([x if x!="all" else "0" for x in args],"/model","/server"),"ARGS_POLICY_DRIFT")
    fail("unexpected projector",lambda:verify_args(args+["--mmproj","x"],"/model","/server"),"ARGS_POLICY_DRIFT")
    fail("trace disabled",lambda:verify_args(args[:-1]+["0"],"/model","/server"),"ARGS_POLICY_DRIFT")
    return {"status":"PASS","checks":len(checks),"cases":checks,"scope":"FIXTURE_ONLY"}
