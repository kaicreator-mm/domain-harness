"""Bounded read-only GGUF v3 directory inventory; no tensor decoding, GPU or inference.
Quantization layouts are a deliberately supported subset of pinned llama.cpp e18d1b2
gguf-py/gguf/constants.py (GGMLQuantizationType and GGML_QUANT_SIZES).
Unknown type/format fails closed. Directory digest is not a full-file identity.
"""
import argparse
import collections
import hashlib
import io
import json
import math
import pathlib
import struct

SCALARS = {0:"B",1:"b",2:"H",3:"h",4:"I",5:"i",6:"f",7:"?",10:"Q",11:"q",12:"d"}
LAYOUTS = {0:("F32",1,4),1:("F16",1,2),2:("Q4_0",32,18),
           8:("Q8_0",32,34),12:("Q4_K",256,144),
           13:("Q5_K",256,176),14:("Q6_K",256,210)}
LIMIT_HEADER = 64 * 1024 * 1024
LIMIT_ITEMS = 1_000_000
LIMIT_NAME = 4096

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

def canonical_sha(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":")).encode()).hexdigest()

class Reader:
    def __init__(self, stream, size):
        self.f=stream
        self.size=size
    def bound(self,n):
        require(isinstance(n,int) and 0<=n<=min(self.size,LIMIT_HEADER)-self.f.tell(),"HEADER_RANGE")
    def read(self,n):
        self.bound(n)
        b=self.f.read(n)
        require(len(b)==n,"SHORT_READ")
        return b
    def skip(self,n):
        self.bound(n)
        self.f.seek(n,1)
    def u(self,fmt):
        return struct.unpack("<"+fmt,self.read(struct.calcsize("<"+fmt)))[0]
    def string(self,keep=True,limit=LIMIT_HEADER):
        n=self.u("Q")
        require(n<=limit,"STRING_LIMIT")
        if keep:
            return self.read(n).decode("utf8")
        self.skip(n)
        return None
    def value(self,t,keep):
        if t in SCALARS:
            v=self.u(SCALARS[t])
            return v if keep else None
        if t==8:
            return self.string(keep,4096 if keep else LIMIT_HEADER)
        if t==9:
            inner=self.u("I");n=self.u("Q")
            require(n<=LIMIT_ITEMS,"ARRAY_LIMIT")
            if inner in SCALARS:
                self.skip(n*struct.calcsize("<"+SCALARS[inner]))
            elif inner==8:
                for _ in range(n):
                    self.string(False)
            else:
                raise ValueError("UNSUPPORTED_ARRAY_TYPE")
            return {"arrayLength":n,"elementType":inner} if keep else None
        raise ValueError("UNSUPPORTED_METADATA_TYPE")

def inventory(stream,size,expected_size=None):
    if expected_size is not None:
        require(size==expected_size,"FILE_SIZE_MISMATCH")
    rd=Reader(stream,size)
    require(rd.read(4)==b"GGUF","MAGIC")
    require(rd.u("I")==3,"VERSION")
    nt,nk=rd.u("Q"),rd.u("Q")
    require(0<nt<=100000 and nk<=100000,"COUNT_LIMIT")
    metadata={};seen=set()
    for _ in range(nk):
        k=rd.string(limit=LIMIT_NAME)
        require(k not in seen,"DUPLICATE_METADATA")
        seen.add(k)
        t=rd.u("I")
        keep=(k in ("general.architecture","general.alignment","general.file_type","general.quantization_version","tokenizer.ggml.model","tokenizer.ggml.pre","tokenizer.ggml.tokens","tokenizer.ggml.bos_token_id","tokenizer.ggml.eos_token_id","tokenizer.ggml.eot_token_id")
              or (not k.startswith(("tokenizer.","general.")) and t in SCALARS))
        v=rd.value(t,keep)
        if keep:
            metadata[k]=v
    arch=metadata.get("general.architecture")
    require(isinstance(arch,str) and bool(arch),"ARCHITECTURE")
    alignment=metadata.get("general.alignment",32)
    require(type(alignment)==int and 1<=alignment<=4096 and alignment&(alignment-1)==0,"ALIGNMENT")
    rows=[];names=set()
    for _ in range(nt):
        name=rd.string(limit=LIMIT_NAME)
        require(name and name not in names,"DUPLICATE_TENSOR")
        names.add(name)
        nd=rd.u("I")
        require(1<=nd<=4,"DIMENSIONS")
        shape=[rd.u("Q") for _ in range(nd)]
        require(all(x>0 for x in shape),"ZERO_DIMENSION")
        typ,offset=rd.u("I"),rd.u("Q")
        require(typ in LAYOUTS,"UNKNOWN_QUANT_TYPE")
        label,block,bs=LAYOUTS[typ]
        require(shape[0]%block==0,"QUANT_ROW_ALIGNMENT")
        elements=math.prod(shape)
        rows.append({"name":name,"shape":shape,"typeId":typ,"offset":offset,"elements":elements,"type":label,"bytes":elements//block*bs})
    start=(stream.tell()+alignment-1)//alignment*alignment
    require(start<=size,"DATA_START")
    ordered=sorted(rows,key=lambda x:x["offset"])
    end=0
    for row in ordered:
        off=row["offset"]
        require(off%alignment==0,"TENSOR_ALIGNMENT")
        require(off>=end,"TENSOR_OVERLAP")
        end=off+row["bytes"]
        require(start+end<=size,"TENSOR_RANGE")
    types=collections.Counter(x["type"] for x in rows)
    type_bytes=collections.Counter()
    groups=collections.defaultdict(list)
    globals_=[]
    for row in rows:
        type_bytes[row["type"]]+=row["bytes"]
        n=row["name"].split(".",2)
        if len(n)==3 and n[0]=="blk" and n[1].isdigit():
            groups[int(n[1])].append(row)
        else:
            globals_.append(row)
    block_count=metadata.get(arch+".block_count")
    if block_count is not None:
        require(type(block_count)==int and 0<block_count<=100000,"BLOCK_COUNT")
        require(set(groups)==set(range(block_count)),"BLOCK_COVERAGE")
    def layer_summary(layer):
        return sorted([{k:v for k,v in row.items() if k not in ("offset","name")}|
                       {"suffix":row["name"].split(".",2)[2]} for row in groups[layer]],key=lambda x:x["suffix"])
    layers=sorted(groups)
    # All tensors are retained in the directory digest; endpoint summaries are just convenience views.
    # Do not assume homogeneous quantization/layout across layers.
    return {"scope":"READ_ONLY_DIRECTORY_NOT_RUNTIME_OR_FULL_HASH",
            "version":3,"fileBytes":size,"dataStart":start,"architecture":arch,
            "metadata":metadata,"tensorCount":nt,"metadataCount":nk,
            "tensorBytes":sum(type_bytes.values()),"elementCount":sum(r["elements"] for r in rows),
            "typeCounts":dict(types),"typeBytes":dict(type_bytes),
            "globalTensors":sorted(globals_,key=lambda x:x["name"]),
            "layerCounts":dict((k,len(groups[k])) for k in layers),
            "firstLayer":layer_summary(layers[0]) if layers else [],
            "lastLayer":layer_summary(layers[-1]) if layers else [],
            "tensorDirectorySha256":canonical_sha(sorted(rows,key=lambda x:x["name"])),
            "layerStructureSha256":{k:canonical_sha(layer_summary(k)) for k in layers},
            "gpu":"NOT_RUN","training":"NOT_RUN"}

def inspect(path,expected_size=None):
    p=pathlib.Path(path)
    with p.open("rb") as f:
        return inventory(f,p.stat().st_size,expected_size)

def fixture(tensors=None,alignment=32,arch="fixture",blocks=1):
    def q(x):return struct.pack("<Q",x)
    def u(x):return struct.pack("<I",x)
    def s(x):
        x=x.encode();return q(len(x))+x
    if tensors is None:
        tensors=[("blk.0.weight",[256,1],12,0),("output.weight",[32,1],2,160)]
    meta=[s("general.architecture")+u(8)+s(arch),
          s("general.alignment")+u(4)+u(alignment),
          s(arch+".block_count")+u(4)+u(blocks)]
    h=b"GGUF"+u(3)+q(len(tensors))+q(len(meta))+b"".join(meta)
    for name,shape,typ,off in tensors:
        h+=s(name)+u(len(shape))+b"".join(q(x) for x in shape)+u(typ)+q(off)
    return h+b"\0"*((-len(h))%32)+b"\0"*512

def self_test():
    checks=[]
    def run(name,data,expect=None,size=None):
        try:
            result=inventory(io.BytesIO(data),len(data),size)
            require(expect is None,"EXPECTED_ERROR")
            checks.append(name)
            return result
        except ValueError as exc:
            if expect is not None and str(exc)==expect:
                checks.append(name)
                return None
            raise
    good=fixture()
    a=run("valid Q4_K and Q4_0",good)
    require(a["typeCounts"]=={"Q4_K":1,"Q4_0":1},"TYPE_COUNTS")
    require(a["tensorBytes"]==162,"TYPE_BYTES")
    require(a["tensorDirectorySha256"]==inventory(io.BytesIO(good),len(good))["tensorDirectorySha256"],"DETERMINISM")
    checks.extend(["type counts","quant bytes","determinism"])
    run("wrong size",good,"FILE_SIZE_MISMATCH",len(good)+1)
    run("magic",b"NOPE"+good[4:],"MAGIC")
    run("version",good[:4]+struct.pack("<I",2)+good[8:],"VERSION")
    run("unknown type",fixture([("blk.0.weight",[256],99,0)]),"UNKNOWN_QUANT_TYPE")
    run("row alignment",fixture([("blk.0.weight",[255,1],12,0)]),"QUANT_ROW_ALIGNMENT")
    run("zero dimension",fixture([("blk.0.weight",[256,0],12,0)]),"ZERO_DIMENSION")
    run("duplicate tensor",fixture([("blk.0.weight",[256],12,0),("blk.0.weight",[256],12,160)]),"DUPLICATE_TENSOR")
    run("overlap",fixture([("blk.0.weight",[256],12,0),("output.weight",[32],2,32)]),"TENSOR_OVERLAP")
    run("unaligned",fixture([("blk.0.weight",[256],12,1)]),"TENSOR_ALIGNMENT")
    run("out of range",fixture([("blk.0.weight",[256],12,1024)]),"TENSOR_RANGE")
    run("block coverage",fixture(blocks=2),"BLOCK_COVERAGE")
    run("alignment not power of two",fixture(alignment=3),"ALIGNMENT")
    run("truncated metadata",good[:28],"HEADER_RANGE")
    return {"status":"PASS","checks":len(checks),"cases":checks,"scope":"SYNTHETIC_PARSER_TESTS_ONLY"}

if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("path",nargs="?")
    ap.add_argument("--expected-size",type=int)
    ap.add_argument("--self-test",action="store_true")
    args=ap.parse_args()
    if args.self_test:
        print(json.dumps(self_test(),sort_keys=True))
    else:
        require(args.path is not None,"PATH_REQUIRED")
        print(json.dumps(inspect(args.path,args.expected_size),sort_keys=True,separators=(",",":")))
