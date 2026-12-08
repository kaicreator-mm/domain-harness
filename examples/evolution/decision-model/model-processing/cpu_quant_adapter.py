"""Bounded CPU packed GGUF reference and fixture-only LoRA export. No model dispatch.
Layout source: llama.cpp e18d1b21505423004e48b85403e3c699407e97c1,
ggml-quants.c 40ffe1e6bfda4797708607684c0de332aec3e06e,
ggml-common.h 1dbbe326d0fc6a5ce8a86d237cb94901340443af,
llama-adapter.cpp 824601ed6f6a0b6f75d7ca429090fd17bc58c65a.
Dequantized FP32 reference, not native MMVQ/MMQ or straight-through quantization.
"""
import argparse, ctypes, hashlib, json, math, pathlib, re, resource, struct, time
import numpy as np
import torch
import torch.nn.functional as F

LAYOUT={2:(32,18,'Q4_0'),12:(256,144,'Q4_K'),14:(256,210,'Q6_K')}

def require(ok,reason):
    if not ok: raise ValueError(reason)
def sha(x):return hashlib.sha256(x).hexdigest()
def halves(a):return np.ascontiguousarray(a).view('<f2').astype(np.float32).reshape(-1,1)
def decode(raw,typ,in_dim,out_dim):
    require(typ in LAYOUT,'QUANT_TYPE')
    block,size,_=LAYOUT[typ]
    require(type(in_dim)==type(out_dim)==int and 0<in_dim<=65536 and 0<out_dim<=262144 and in_dim%block==0 and in_dim*out_dim<=32_000_000,'ROW_SHAPE')
    require(len(raw)==in_dim*out_dim//block*size,'PACKED_SIZE')
    x=np.frombuffer(raw,np.uint8).reshape(-1,size)
    if typ==2:
        d=halves(x[:,:2]);q=x[:,2:]
        z=d*(np.concatenate((q&15,q>>4),axis=1).astype(np.float32)-8)
    elif typ==12:
        d=halves(x[:,:2]);m=halves(x[:,2:4]);s=x[:,4:16];q=x[:,16:].reshape(-1,4,32)
        sc=np.concatenate((s[:,:4]&63,(s[:,8:]&15)|((s[:,:4]>>6)<<4)),axis=1).astype(np.float32)
        mn=np.concatenate((s[:,4:8]&63,(s[:,8:]>>4)|((s[:,4:8]>>6)<<4)),axis=1).astype(np.float32)
        vals=np.stack((q&15,q>>4),axis=2).reshape(-1,8,32).astype(np.float32)
        z=(d*sc)[:,:,None]*vals-(m*mn)[:,:,None]
    else:
        ql=x[:,:128].reshape(-1,2,64);qh=x[:,128:192].reshape(-1,2,32)
        s=x[:,192:208].view(np.int8).reshape(-1,2,8).astype(np.float32)
        low=np.stack((ql[:,:,:32]&15,ql[:,:,32:]&15,ql[:,:,:32]>>4,ql[:,:,32:]>>4),axis=2)
        hi=np.stack(tuple((qh>>i)&3 for i in (0,2,4,6)),axis=2)
        q=(low|(hi<<4)).astype(np.float32)-32
        z=halves(x[:,208:210])[:,None,None]*(s.reshape(-1,2,4,2).repeat(16,axis=-1)*q)
    require(np.isfinite(z).all(),'NONFINITE_WEIGHT')
    return np.ascontiguousarray(z.reshape(out_dim,in_dim),dtype=np.float32)

def fixture_bytes(typ,in_dim,out_dim,seed):
    block,size,_=LAYOUT[typ];g=np.random.default_rng(seed);n=in_dim*out_dim//block
    x=g.integers(0,256,(n,size),dtype=np.uint8)
    def store(off,values):x[:,off:off+2]=np.asarray(values,dtype='<f2').reshape(n,1).view(np.uint8)
    if typ==2:store(0,g.uniform(-.008,.008,n))
    elif typ==12:store(0,g.uniform(.0001,.0005,n));store(2,g.uniform(.0001,.0005,n))
    else:store(208,g.uniform(-.00003,.00003,n))
    return x.tobytes()

def oracle(lib,raw,typ,in_dim,out_dim):
    a=np.empty((out_dim,in_dim),np.float32)
    lib.ref_dequant(typ,raw,a.ctypes.data_as(ctypes.POINTER(ctypes.c_float)),in_dim*out_dim//LAYOUT[typ][0]);return a

def delta(x,a,b):return (x@a.T)@b.T

def strings(s):
    x=s.encode();return struct.pack('<Q',len(x))+x

def pad(x):return (-x)%32

# These exact target policies are derived from E27 actual directory receipts.
# Synthetic fixtures must not be applied to the actual checkpoint.
TARGETS={'llama':{'blk.41.attn_output.weight':(2048,2048),'blk.41.attn_v.weight':(2048,256)},
         'minicpm5_moe':{'blk.27.attn_output.weight':(4096,2048)},
         'gemma4':{'blk.47.attn_k.weight':(3840,512)}}

def factors_ok(arch,factors):
    require(arch in TARGETS and isinstance(factors,dict) and bool(factors),'ARCH_OR_TARGETS')
    require(set(factors)<=set(TARGETS[arch]),'TARGET_NOT_ADMITTED')
    for name,(a,b) in factors.items():
        i,o=TARGETS[arch][name]
        require(a.shape==(4,i) and b.shape==(o,4) and a.dtype==b.dtype==np.float32,'FACTOR_SHAPE_OR_DTYPE')
        require(np.isfinite(a).all() and np.isfinite(b).all(),'FACTOR_NONFINITE')

def export(arch,factors):
    factors_ok(arch,factors)
    meta={'general.architecture':arch,'general.type':'adapter','adapter.type':'lora','adapter.lora.alpha':4.0}
    kv=b''.join(strings(k)+struct.pack('<I',8)+strings(v) if isinstance(v,str) else strings(k)+struct.pack('<If',6,v) for k,v in meta.items())
    directory=[];payload=bytearray()
    for name,pair in sorted(factors.items()):
        for suffix,a in zip(('.lora_a','.lora_b'),pair):
            payload.extend(b'\0'*pad(len(payload)));offset=len(payload)
            directory.append(strings(name+suffix)+struct.pack('<IQQIQ',2,a.shape[1],a.shape[0],0,offset))
            payload.extend(np.ascontiguousarray(a,dtype='<f4').tobytes())
    header=b'GGUF'+struct.pack('<IQQ',3,len(directory),len(meta))+kv+b''.join(directory)
    return header+b'\0'*pad(len(header))+payload

def read_adapter(raw,arch,expected_targets):
    pos=0
    def get(n):
        nonlocal pos
        require(0<=n<=len(raw)-pos,'TRUNCATED');x=raw[pos:pos+n];pos+=n;return x
    def unpack(fmt):return struct.unpack('<'+fmt,get(struct.calcsize('<'+fmt)))
    def st():
        n,=unpack('Q');require(n<=4096,'STRING_LIMIT');return get(n).decode()
    require(get(4)==b'GGUF','MAGIC');ver,nt,nk=unpack('IQQ')
    require(ver==3 and nt==2*len(expected_targets) and nk==4 and 0<nt<=8,'HEADER')
    meta={}
    for _ in range(nk):
        k=st();t,=unpack('I');require(k not in meta,'DUPLICATE_METADATA')
        require(t in (6,8),'METADATA_TYPE');meta[k]=st() if t==8 else unpack('f')[0]
    require(meta=={'general.architecture':arch,'general.type':'adapter','adapter.type':'lora','adapter.lora.alpha':4.0},'METADATA_PIN')
    rows={}
    for _ in range(nt):
        name=st();nd,=unpack('I');require(nd==2,'DIMENSIONS');i,o,t,offset=unpack('QQIQ')
        require(name not in rows and t==0 and i>0 and o>0 and offset%32==0,'TENSOR_DIRECTORY');rows[name]=(i,o,offset)
    start=pos+pad(pos);require(start<=len(raw),'DATA_START');require(not any(raw[pos:start]),'HEADER_PADDING')
    end=0;out={};expected={n+s for n in expected_targets for s in ('.lora_a','.lora_b')}
    require(set(rows)==expected,'TENSOR_SET')
    for name,(i,o,off) in sorted(rows.items(),key=lambda v:v[1][2]):
        require(off==end+pad(end) and start+off+4*i*o<=len(raw),'TENSOR_RANGE')
        require(not any(raw[start+end:start+off]),'DATA_PADDING')
        end=off+4*i*o;out[name]=np.frombuffer(raw,dtype='<f4',count=i*o,offset=start+off).reshape(o,i).copy()
    require(start+end==len(raw),'TRAILING_BYTES')
    pairs={n:(out[n+'.lora_a'],out[n+'.lora_b']) for n in expected_targets};factors_ok(arch,pairs);return pairs

def tests(lib):
    checks=[];oracle_results=[]
    def check(name,ok):require(bool(ok),name);checks.append(name)
    def reject(name,fn,reason):
        try:fn()
        except ValueError as e:check(name,str(e)==reason)
        else:raise ValueError(name)
    for typ,(block,size,name) in LAYOUT.items():
        raw=fixture_bytes(typ,block,256,100+typ);a=decode(raw,typ,block,256);b=oracle(lib,raw,typ,block,256)
        err=float(np.max(np.abs(a-b)));check(name+' 256 C oracle blocks',err==0)
        oracle_results.append({'type':name,'blocks':256,'values':a.size,'maxAbsError':err,'rawSHA256':sha(raw)})
        reject(name+' truncation',lambda:decode(raw[:-1],typ,block,256),'PACKED_SIZE')
        reject(name+' row alignment',lambda:decode(raw,typ,block-1,256),'ROW_SHAPE')
    raw=struct.pack('<e',.5)+bytes([0xF0]*16)
    check('Q4_0 nibble known answer',np.array_equal(decode(raw,2,32,1)[0],np.array([-4.]*16+[3.5]*16)))
    reject('unknown quant type',lambda:decode(b'',99,32,1),'QUANT_TYPE')
    reject('NaN scale',lambda:decode(struct.pack('<e',float('nan'))+bytes(16),2,32,1),'NONFINITE_WEIGHT')
    g=torch.Generator().manual_seed(31);h=torch.randn(3,32,dtype=torch.double,generator=g);w=torch.from_numpy(decode(fixture_bytes(2,32,5,31),2,32,5)).double()
    a=torch.randn(2,32,dtype=torch.double,generator=g).requires_grad_();b=torch.randn(5,2,dtype=torch.double,generator=g).requires_grad_()
    check('frozen quantized matmul LoRA gradient',torch.autograd.gradcheck(lambda a,b:F.linear(h,w)+delta(h,a,b),(a,b),fast_mode=True))
    return checks,oracle_results

def fit(typ,arch,name,in_dim,out_dim,seed):
    raw=fixture_bytes(typ,in_dim,out_dim,seed);w=torch.from_numpy(decode(raw,typ,in_dim,out_dim));g=torch.Generator().manual_seed(seed)
    x=torch.randn(8,in_dim,generator=g)/math.sqrt(in_dim);xt=torch.randn(4,in_dim,generator=g)/math.sqrt(in_dim)
    a=(torch.randn(4,in_dim,generator=g)*.02).requires_grad_();b=torch.zeros(out_dim,4,requires_grad=True)
    ta=torch.randn(4,in_dim,generator=g)*.1;tb=torch.randn(out_dim,4,generator=g)*.1
    y=F.linear(x,w)+delta(x,ta,tb);yt=F.linear(xt,w)+delta(xt,ta,tb)
    base=F.linear(x,w);wt=w._version;zero=torch.equal(base,base+delta(x,a,b));require(zero,'ZERO_DELTA')
    def loss(x,y):return F.mse_loss(F.linear(x,w)+delta(x,a,b),y)
    with torch.no_grad():l0=float(loss(x,y));c0=float(loss(xt,yt))
    opt=torch.optim.Adam([a,b],lr=.01);curve=[]
    for _ in range(8):
        opt.zero_grad(set_to_none=True);loss(x,y).backward();require(all(torch.isfinite(t.grad).all() for t in (a,b)),'GRADIENT');opt.step()
        with torch.no_grad():curve.append(float(loss(x,y)))
    with torch.no_grad():c1=float(loss(xt,yt));require(curve[-1]<l0 and w._version==wt and w.grad is None,'FIT_OR_FROZEN')
    pair=(a.detach().numpy().copy(),b.detach().numpy().copy());return pair,{'architecture':arch,'target':name,'quant':LAYOUT[typ][2],'input':in_dim,'output':out_dim,'parameters':a.numel()+b.numel(),'packedBytes':len(raw),'packedSHA256':sha(raw),'updates':8,'initialMSE':l0,'finalMSE':curve[-1],'curve':curve,'calBefore':c0,'calAfter':c1,'zeroDelta':zero}

def main(oracle_path,outdir):
    torch.set_num_threads(2);start=time.monotonic();lib=ctypes.CDLL(str(oracle_path.resolve()));lib.ref_dequant.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.POINTER(ctypes.c_float),ctypes.c_int];lib.ref_dequant.restype=None
    checks,oracles=tests(lib);runs=[];by={}
    for i,(typ,arch,name,ind,out) in enumerate([(12,'llama','blk.41.attn_output.weight',2048,2048),(14,'llama','blk.41.attn_v.weight',2048,256),(12,'minicpm5_moe','blk.27.attn_output.weight',4096,2048),(2,'gemma4','blk.47.attn_k.weight',3840,512)]):
        pair,row=fit(typ,arch,name,ind,out,314+i);by.setdefault(arch,{})[name]=pair;runs.append(row)
    exports=[]
    def check(name,ok):require(bool(ok),name);checks.append(name)
    def reject(name,fn,reason):
        try:fn()
        except ValueError as e:check(name,str(e)==reason)
        else:raise ValueError(name)
    for arch,factors in by.items():
        raw=export(arch,factors);p=outdir/(arch+'-SYNTHETIC-DO-NOT-APPLY.gguf');p.write_bytes(raw);loaded=read_adapter(p.read_bytes(),arch,set(factors));err=0.
        for n,(a,b) in factors.items():
            c,d=loaded[n];check(arch+' '+n+' exact factors',np.array_equal(a,c) and np.array_equal(b,d));x=torch.ones(2,a.shape[1]);err=max(err,float((delta(x,torch.from_numpy(a),torch.from_numpy(b))-delta(x,torch.from_numpy(c),torch.from_numpy(d))).abs().max()))
        check(arch+' exact reloaded delta',err==0);exports.append({'architecture':arch,'targets':sorted(factors),'bytes':len(raw),'sha256':sha(raw),'deltaMaxError':err,'scope':'SYNTHETIC_NOT_APPLICABLE_TO_REAL_MODEL'})
        reject(arch+' truncated file',lambda:read_adapter(raw[:-1],arch,set(factors)),'TENSOR_RANGE')
        reject(arch+' trailing file',lambda:read_adapter(raw+b'0',arch,set(factors)),'TRAILING_BYTES')
    f=by['gemma4'];pair=next(iter(f.values()))
    reject('Gemma tied output rejected',lambda:export('gemma4',{'output.weight':pair}),'TARGET_NOT_ADMITTED')
    reject('Gemma independent full V rejected',lambda:export('gemma4',{'blk.47.attn_v.weight':pair}),'TARGET_NOT_ADMITTED')
    reject('wrong architecture rejected',lambda:read_adapter(export('gemma4',f),'llama',set(f)),'METADATA_PIN')
    return {'status':'PASS_CPU_PACKED_FIXTURE_AND_FORMAT_ROUNDTRIP_ONLY','torch':torch.__version__,'numpy':np.__version__,'checks':checks,'oracle':oracles,'fits':runs,'exports':exports,'updates':sum(x['updates'] for x in runs),'wallSeconds':time.monotonic()-start,'peakRSSMiB':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,'nativeModelCalls':0,'realModelUpdates':0,'gpu':'NOT_RUN','nativeReload':'NOT_RUN','qualification':'NOT_EVALUATED'}

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--oracle',type=pathlib.Path,required=True);p.add_argument('--out',type=pathlib.Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);print(json.dumps(main(a.oracle,a.out),indent=2))
