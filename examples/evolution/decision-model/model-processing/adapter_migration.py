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
    require(arch in ("llama","minicpm5_moe","gemma4"),"UNSUPPORTED_ARCHITECTURE")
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

def gemma_plan(inv,rank,arch,meta,layers,glob,last):
    # Only the observed Gemma4 12B text GGUF profile; other variants fail closed.
    require(layers==48 and meta.get("gemma4.embedding_length")==3840,"GEMMA_VARIANT_UNVERIFIED")
    require(meta.get("gemma4.attention.head_count")==16 and meta.get("gemma4.attention.key_length")==512
            and meta.get("gemma4.attention.value_length")==512 and meta.get("gemma4.attention.key_length_swa")==256
            and meta.get("gemma4.attention.value_length_swa")==256 and meta.get("gemma4.attention.sliding_window")==1024
            and meta.get("gemma4.attention.shared_kv_layers")==0 and meta.get("gemma4.feed_forward_length")==15360
            and meta.get("gemma4.final_logit_softcapping")==30,"GEMMA_HPARAMS")
    emb=glob.get("token_embd.weight")
    require(emb is not None and emb["shape"]==[3840,262144] and emb["type"]=="Q6_K","GEMMA_EMBEDDING")
    require("output.weight" not in glob,"GEMMA_OUTPUT_VARIANT")
    first=index(inv.get("firstLayer"),"suffix")
    fingerprints=inv["layerStructureSha256"]
    # Bind representative summaries to every claimed group before projecting targets.
    import hashlib
    def digest(rows):
        return hashlib.sha256(json.dumps(sorted(rows,key=lambda x:x["suffix"]),sort_keys=True,separators=(",",":")).encode()).hexdigest()
    require(digest(inv["firstLayer"])==fingerprints["0"] and digest(inv["lastLayer"])==fingerprints["47"],"GEMMA_REPRESENTATIVE_FINGERPRINT")
    swa=[i for i in range(layers) if fingerprints[str(i)]==fingerprints["0"]]
    full=[i for i in range(layers) if fingerprints[str(i)]==fingerprints["47"]]
    require(len(swa)==40 and full==list(range(5,48,6)) and set(swa).isdisjoint(full),"GEMMA_LAYER_PATTERN")
    require(all(inv["layerCounts"][str(i)]==14 for i in swa) and all(inv["layerCounts"][str(i)]==13 for i in full),"GEMMA_LAYER_COUNTS")
    targets={"head":{"kind":"OUTPUT_HEAD","state":"BLOCKED_OUTPUT_ONLY_ISOLATION_UNVERIFIED",
                     "reason":"No output.weight; inspected Gemma loader duplicates token_embd for output. Independent output-only adapter and input embedding isolation not established.",
                     "hypotheticalRankParameters":rank*(3840+262144)}}
    def matrix(group,layer,row,suffix,shape,kind):
        require(row is not None and row["shape"]==shape,"GEMMA_TARGET_SHAPE:"+group+":"+suffix)
        require(row["type"]=="Q4_0","GEMMA_TARGET_QUANT:"+suffix)
        require(rank<=min(shape),"RANK_EXCEEDS_DIMENSION")
        targets[group+":"+suffix]={"tensor":"blk."+str(layer)+"."+suffix,"shape":shape,"quant":"Q4_0","kind":kind,
            "rank":rank,"trainableParameterCount":rank*sum(shape),"state":"STATIC_TARGET_ONLY_REQUIRES_NATIVE_PARITY_AND_FIT"}
    for group,layer,rows,head_width,k_width in [("SWA",swa[-1],first,4096,2048),("FULL",full[-1],last,8192,512)]:
        for suffix,shape in {"attn_q.weight":[3840,head_width],"attn_k.weight":[3840,k_width],
                             "attn_output.weight":[head_width,3840],"ffn_gate.weight":[3840,15360],
                             "ffn_up.weight":[3840,15360],"ffn_down.weight":[15360,3840]}.items():
            kind="COUPLED_K_V_PROJECTION" if group=="FULL" and suffix=="attn_k.weight" else group+"_MATRIX"
            matrix(group,layer,rows.get(suffix),suffix,shape,kind)
        if group=="SWA":
            matrix(group,layer,rows.get("attn_v.weight"),"attn_v.weight",[3840,2048],"SWA_MATRIX")
        else:
            require("attn_v.weight" not in rows,"GEMMA_FULL_V_VARIANT")
            targets["FULL:attn_v.weight"]={"kind":"COUPLED_K_V_PROJECTION","state":"BLOCKED_NO_INDEPENDENT_V_TENSOR",
                "reason":"Inspected runtime uses Kcur as Vcur before separate normalization; K adaptation affects both."}
    return {"architecture":arch,"directorySha256":inv["tensorDirectorySha256"],"blockCount":layers,"lastBlock":47,
            "hidden":3840,"vocabSize":262144,"layerGroups":{"SWA":swa,"FULL":full},
            "tokenizer":{"metadataOnly":True,"model":meta.get("tokenizer.ggml.model"),"bos":meta.get("tokenizer.ggml.bos_token_id"),"eos":meta.get("tokenizer.ggml.eos_token_id")},
            "targets":targets,"blockedFamilies":[{"family":"OUTPUT_ONLY","reason":"Tied mapping needs actual input/output isolation proof"},
              {"family":"FULL_INDEPENDENT_V","reason":"No independent V tensor"},
              {"family":"LOGIT_AND_SUFFIX_PARITY","reason":"Q4_0 native path, proportional RoPE, post norms and tanh softcap require actual parity; not inherited from MiniCPM5"}],
            "sourceInspection":{"path":"src/models/gemma4.cpp","sha256":"8f996d2d14be15a6c0e04347e576e0b2e29ae5a8f495e1d197dd89e4398c664f","job":"job_01M9A2XCND00W0WE4DP93PFB7G","scope":"LOCAL_SOURCE_FILE_INSPECTION_NOT_FRESH_GIT_REV_OR_RUNTIME"},
            "status":"STATIC_PLAN_NOT_TRAINING_OR_QUALIFICATION"}

def target_plan(inv,rank=4):
    require(type(rank)==int and rank>0,"RANK")
    arch,meta,layers,glob,last=validate(inv)
    if arch=="gemma4":
        return gemma_plan(inv,rank,arch,meta,layers,glob,last)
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
        same=prev is not None and t.get("shape") is not None and prev.get("shape")==t.get("shape") and prev.get("quant")==t.get("quant") and prev.get("kind")==t.get("kind")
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

def gemma_regression(inv):
    import copy
    p=target_plan(inv)
    checks=[]
    def check(name,ok):
        require(ok,name);checks.append(name)
    t=p["targets"]
    check("actual Gemma layer groups",len(p["layerGroups"]["SWA"])==40 and len(p["layerGroups"]["FULL"])==8)
    check("SWA uses last corresponding layer",t["SWA:attn_q.weight"]["tensor"]=="blk.46.attn_q.weight")
    check("FULL uses last global layer",t["FULL:attn_q.weight"]["tensor"]=="blk.47.attn_q.weight")
    check("head isolated mapping blocked",t["head"]["state"]=="BLOCKED_OUTPUT_ONLY_ISOLATION_UNVERIFIED")
    check("head hypothetical rank4",t["head"]["hypotheticalRankParameters"]==1063936)
    check("full K coupled",t["FULL:attn_k.weight"]["kind"]=="COUPLED_K_V_PROJECTION")
    check("full independent V blocked",t["FULL:attn_v.weight"]["state"]=="BLOCKED_NO_INDEPENDENT_V_TENSOR")
    check("SWA separate V",t["SWA:attn_v.weight"]["trainableParameterCount"]==23552)
    check("full Q geometry",t["FULL:attn_q.weight"]["trainableParameterCount"]==48128)
    check("SWA Q geometry",t["SWA:attn_q.weight"]["trainableParameterCount"]==31744)
    check("FFN geometry",t["FULL:ffn_up.weight"]["trainableParameterCount"]==76800)
    for name,mut,reason in [
        ("wrong hparams",lambda x:x["metadata"].update({"gemma4.final_logit_softcapping":0}),"GEMMA_HPARAMS"),
        ("representative drift",lambda x:x["firstLayer"][0].update({"shape":[3840,512]}),"GEMMA_REPRESENTATIVE_FINGERPRINT"),
        ("group drift",lambda x:x["layerStructureSha256"].update({"46":x["layerStructureSha256"]["47"]}),"GEMMA_LAYER_PATTERN")]:
        x=copy.deepcopy(inv);mut(x)
        try:target_plan(x)
        except ValueError as e:check(name,str(e)==reason)
        else:raise ValueError(name)
    return {"checks":len(checks),"cases":checks}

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
    tests=self_test(by["minicpm5-2b"],by["minicpm5-15b-a2.5b"]) if regression else "NOT_RUN"
    if regression and "gemma-4-12b" in by:
        g=gemma_regression(by["gemma-4-12b"])
        tests["cases"]+=g["cases"];tests["checks"]+=g["checks"]
    return {"tests":tests,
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
