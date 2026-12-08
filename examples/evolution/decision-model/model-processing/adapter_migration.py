"""Read-only adapter target and migration planning from GGUF inventory evidence.
Does not read tensor payloads, infer tokenizer equivalence, produce adapter bytes,
authorize training or qualify a model. Unknown architectures are blocked.
"""
import argparse
import json
import re

def require(ok, reason):
    if not ok:
        raise ValueError(reason)

HEX=re.compile(r"^[0-9a-f]{64}$")

def index(rows,key):
    require(isinstance(rows,list),"ROWS_REQUIRED")
    out={}
    for row in rows:
        name=row.get(key)
        shape=row.get("shape")
        require(isinstance(name,str) and name and name not in out,"BAD_OR_DUPLICATE_TARGET")
        require(isinstance(shape,list) and shape and all(type(d)==int and d>0 for d in shape),"BAD_SHAPE")
        require(isinstance(row.get("type"),str) and row["type"],"BAD_TYPE")
        out[name]=row
    return out

def validate(inv):
    require(inv.get("scope")=="READ_ONLY_DIRECTORY_NOT_RUNTIME_OR_FULL_HASH","INVENTORY_SCOPE")
    require(bool(HEX.fullmatch(inv.get("tensorDirectorySha256",""))),"DIRECTORY_PIN")
    arch=inv.get("architecture")
    meta=inv.get("metadata",{})
    require(meta.get("general.architecture")==arch,"ARCHITECTURE_CONFLICT")
    require(arch in ("llama","minicpm5_moe"),"UNSUPPORTED_ARCHITECTURE")
    layers=meta.get(arch+".block_count")
    require(type(layers)==int and layers>0,"BLOCK_COUNT")
    lc=inv.get("layerCounts",{})
    fp=inv.get("layerStructureSha256",{})
    require(set(lc)==set(fp)==set(str(i) for i in range(layers)),"LAYER_COVERAGE")
    require(all(type(x)==int and x>0 for x in lc.values()),"LAYER_COUNTS")
    require(all(isinstance(x,str) and HEX.fullmatch(x) for x in fp.values()),"LAYER_FINGERPRINT")
    glob=index(inv.get("globalTensors"),"name")
    last=index(inv.get("lastLayer"),"suffix")
    require(sum(lc.values())+len(glob)==inv.get("tensorCount"),"TENSOR_COUNT")
    require(len(last)==lc[str(layers-1)],"LAST_LAYER_COUNT")
    return arch,meta,layers,glob,last

def target_plan(inv,rank=4):
    require(type(rank)==int and rank>0,"RANK")
    arch,meta,layers,glob,last=validate(inv)
    hidden=meta.get(arch+".embedding_length")
    require(type(hidden)==int and hidden>0,"HIDDEN")
    qheads=meta.get(arch+".attention.head_count")
    kvheads=meta.get(arch+".attention.head_count_kv")
    keydim=meta.get(arch+".attention.key_length")
    valuedim=meta.get(arch+".attention.value_length")
    require(all(type(x)==int and x>0 for x in [qheads,kvheads,keydim,valuedim]),"ATTENTION_METADATA")
    def target(name,row,expected,kind):
        require(row is not None,"TARGET_MISSING:"+name)
        require(row["shape"]==expected,"TARGET_SHAPE:"+name)
        require(row["type"] in ("Q4_K","Q6_K","Q4_0","Q5_K","F16","F32"),"TARGET_TYPE:"+name)
        require(rank<=min(expected),"RANK_EXCEEDS_DIMENSION")
        return {"tensor":name,"shape":expected,"quant":row["type"],"kind":kind,
                "rank":rank,"trainableParameterCount":rank*sum(expected),
                "state":"STATIC_TARGET_ONLY_REQUIRES_NATIVE_PARITY_AND_FIT"}
    head=glob.get("output.weight")
    emb=glob.get("token_embd.weight")
    require(emb is not None and len(emb["shape"])==2 and emb["shape"][0]==hidden,"EMBEDDING_SHAPE")
    vocab=emb["shape"][1]
    targets={}
    if head is not None:
        targets["head"]=target("output.weight",head,[hidden,vocab],"INDEPENDENT_OUTPUT_HEAD")
    else:
        # Absence alone does not establish tied output; do not modify input embedding.
        targets["head"]={"state":"BLOCKED_OUTPUT_MAPPING_UNVERIFIED","kind":"OUTPUT_HEAD"}
    prefix="blk."+str(layers-1)+"."
    expected={"attn_q.weight":[hidden,qheads*keydim],"attn_k.weight":[hidden,kvheads*keydim],
              "attn_v.weight":[hidden,kvheads*valuedim],"attn_output.weight":[qheads*valuedim,hidden]}
    if arch=="minicpm5_moe":
        expected["attn_gate.weight"]=[hidden,qheads*valuedim]
    else:
        ff=meta.get(arch+".feed_forward_length")
        require(type(ff)==int and ff>0,"FFN_METADATA")
        expected.update({"ffn_gate.weight":[hidden,ff],"ffn_up.weight":[hidden,ff],"ffn_down.weight":[ff,hidden]})
    for suffix,shape in expected.items():
        targets[suffix]=target(prefix+suffix,last.get(suffix),shape,"LAST_BLOCK_MATRIX")
    blocked=[]
    if arch=="minicpm5_moe":
        blocked.append({"family":"EXPERT_AND_ROUTER","reason":"3D expert matrices and routing semantics require specialized adapter and native parity; no dense flattening"})
    return {"architecture":arch,"directorySha256":inv["tensorDirectorySha256"],"blockCount":layers,
            "lastBlock":layers-1,"hidden":hidden,"vocabSize":vocab,
            "tokenizer":{"metadataOnly":True,"model":meta.get("tokenizer.ggml.model"),
                         "pre":meta.get("tokenizer.ggml.pre"),"bos":meta.get("tokenizer.ggml.bos_token_id"),
                         "eos":meta.get("tokenizer.ggml.eos_token_id")},
            "targets":targets,"blockedFamilies":blocked,
            "status":"STATIC_PLAN_NOT_TRAINING_OR_QUALIFICATION"}

def migration(old,new,rank=4):
    a=target_plan(old,rank)
    b=target_plan(new,rank)
    decisions=[]
    for key,t in b["targets"].items():
        prev=a["targets"].get(key)
        same=prev is not None and t.get("shape") is not None and prev.get("shape")==t.get("shape") and prev.get("quant")==t.get("quant")
        status="REUSE_ALGORITHM_ONLY_REVALIDATE_NATIVE" if same else "ADAPT_TARGET_AND_REVALIDATE_NATIVE"
        if t["state"].startswith("BLOCKED"):
            status=t["state"]
        decisions.append({"target":key,"source":prev,"destination":t,"decision":status,
                          "adapterPayloadReuse":"NOT_AUTHORIZED"})
    return {"sourceArchitecture":a["architecture"],"destinationArchitecture":b["architecture"],
            "sourceDirectory":a["directorySha256"],"destinationDirectory":b["directorySha256"],
            "architectureChanged":a["architecture"]!=b["architecture"],
            "tokenizerEquivalence":"UNPROVEN_METADATA_ONLY",
            "runtimeParity":"NOT_RUN","training":"NOT_RUN","qualification":"NOT_QUALIFIED",
            "commonBusinessContract":"REUSE_SEMANTIC_CONTRACT_ONLY_RECOMPILE_MODEL_TOKENS",
            "decisions":decisions,"blockedFamilies":b["blockedFamilies"]}

def self_test(dense,moe):
    import copy
    checks=[]
    def check(name,cond):
        require(cond,name);checks.append(name)
    def rejects(name,fn,reason):
        try:fn()
        except ValueError as e:
            check(name,str(e)==reason);return
        raise ValueError(name)
    d=target_plan(dense);m=target_plan(moe)
    check("actual dense last block",d["lastBlock"]==41)
    check("actual moe last block",m["lastBlock"]==27)
    check("same head dimensions count",d["targets"]["head"]["trainableParameterCount"]==m["targets"]["head"]["trainableParameterCount"]==530432)
    check("dense attention output",d["targets"]["attn_output.weight"]["trainableParameterCount"]==16384)
    check("moe attention output",m["targets"]["attn_output.weight"]["trainableParameterCount"]==24576)
    check("dense FFN count",d["targets"]["ffn_up.weight"]["trainableParameterCount"]==32768)
    check("moe expert excluded",m["blockedFamilies"][0]["family"]=="EXPERT_AND_ROUTER")
    x=migration(moe,dense);y=migration(dense,moe)
    check("bidirectional architecture change",x["architectureChanged"] and y["architectureChanged"])
    check("head algorithm reuse only",next(z for z in x["decisions"] if z["target"]=="head")["decision"]=="REUSE_ALGORITHM_ONLY_REVALIDATE_NATIVE")
    check("attention shape revalidation",next(z for z in x["decisions"] if z["target"]=="attn_output.weight")["decision"]=="ADAPT_TARGET_AND_REVALIDATE_NATIVE")
    check("all adapter bytes prohibited",all(z["adapterPayloadReuse"]=="NOT_AUTHORIZED" for z in x["decisions"]+y["decisions"]))
    check("tokenizer metadata not equivalent",x["tokenizerEquivalence"]=="UNPROVEN_METADATA_ONLY")
    z=copy.deepcopy(dense);z["architecture"]="unknown";z["metadata"]["general.architecture"]="unknown"
    rejects("unknown architecture blocks",lambda:target_plan(z),"UNSUPPORTED_ARCHITECTURE")
    z=copy.deepcopy(dense);z["lastLayer"][0]["shape"]=[2048,512]
    rejects("wrong matrix shape blocks",lambda:target_plan(z),"TARGET_SHAPE:blk.41.attn_k.weight")
    z=copy.deepcopy(dense);z["globalTensors"]=[t for t in z["globalTensors"] if t["name"]!="output.weight"];z["tensorCount"]-=1
    check("missing head does not imply tied",target_plan(z)["targets"]["head"]["state"]=="BLOCKED_OUTPUT_MAPPING_UNVERIFIED")
    z=copy.deepcopy(dense);z["layerStructureSha256"].pop("41")
    rejects("missing layer fingerprint",lambda:target_plan(z),"LAYER_COVERAGE")
    rejects("invalid rank",lambda:target_plan(dense,0),"RANK")
    rejects("oversized rank",lambda:target_plan(dense,4096),"RANK_EXCEEDS_DIMENSION")
    return {"status":"PASS","checks":len(checks),"cases":checks,"scope":"ACTUAL_DIRECTORY_BASED_PLANNING_AND_SYNTHETIC_MUTATIONS_ONLY"}

def main(receipt,regression=False):
    models=receipt["models"]
    by={m["model"]:m["inventory"] for m in models}
    require(len(by)==len(models) and len(by)>0,"MODEL_SET")
    plans={}
    unsupported={}
    for k,v in by.items():
        try:
            plans[k]=target_plan(v)
        except ValueError as e:
            unsupported[k]=str(e)
    return {"tests":self_test(by["minicpm5-2b"],by["minicpm5-15b-a2.5b"]) if regression else "NOT_RUN",
            "plans":plans,"blockedModels":unsupported,
            "migration":[{"sourceModel":a,"targetModel":b,**migration(by[a],by[b])}
                         for a in plans for b in plans if a!=b]}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("receipt")
    p.add_argument("--dense-moe-regression",action="store_true")
    a=p.parse_args()
    with open(a.receipt,encoding="utf8") as f:
        print(json.dumps(main(json.load(f),a.dense_moe_regression),indent=2,sort_keys=True))
