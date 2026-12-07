"""M130 M03-LA paired train-only data compiler. No model weights, dev or heldout.
A1 uses identical 180 task stages. A2/A3 share same 186 raw paragraphs and
120 original en/zh replay texts. Record actual token counts, not training claims.
"""
import argparse,collections,hashlib,json,pathlib,sys
from tokenizers import Tokenizer
HERE=pathlib.Path(__file__).resolve().parent;C=HERE.parent/"r52-dm2-compact";sys.path.insert(0,str(C))
from integrated_technical import prompt_for,canon,prior
from formal_dev_runner import load,sha,MANIFEST_SHA,POLICY_SHA
def main():
 p=argparse.ArgumentParser()
 for n in ["source","tokenizer","extended","out"]:p.add_argument("--"+n,type=pathlib.Path,required=True)
 a=p.parse_args();ref=HERE.parent/"r52-dm2-reference";man=load(ref/"m125-reference-manifest.json",MANIFEST_SHA);load(ref/"m125-threshold-policy.json",POLICY_SHA)
 m=man["languageTrain"];raw=a.source.read_bytes();assert sha(raw)==m["monolingual"]["sha256"]
 wiki=[json.loads(s) for s in raw.splitlines()];assert len(wiki)==186
 old=load(C/"m113-compact-train.json",m["sourceReplaySha256"]);my=load(ref/"my-train-reviewed.json",m["domainSha256"]);assert len(old)==120 and len(my)==60
 assert all(r["status"]=="SELF_REVIEWED_RESEARCH_TRAIN_ONLY_NOT_NATIVE_CERTIFIED" for r in my)
 assert prior.sha(a.tokenizer)==prior.PINS["tokenizer.json"] and prior.sha(a.extended)=="820020880586d23d3984159db28922fe7f3ee18242ca952bd970face9d1d6598"
 tok={"original":Tokenizer.from_file(str(a.tokenizer)),"extended":Tokenizer.from_file(str(a.extended))}
 assert all(tok["extended"].token_to_id(k)==v for k,v in tok["original"].get_vocab().items())
 plan={"cpt":[{"id":r["id"],"family":r["family"],"language":"my","text":r["text"],"source":"M120/M121"} for r in wiki]+[{"id":"replay:"+r["id"],"family":r["family"],"language":r["prompt"]["language"],"text":prompt_for(r["prompt"],[])+canon(r["completion"]),"source":"M113_TRAIN_REPLAY"} for r in old],"sft":[{"id":r["id"],"family":r["family"],"language":r["prompt"]["language"],"prompt":prompt_for(r["prompt"],[]),"target":canon(r["completion"])} for r in old+my]}
 assert len({r["id"] for r in plan["cpt"]})==306 and len({r["id"] for r in plan["sft"]})==180
 a.out.mkdir(parents=True,exist_ok=False);metrics={};audits=[]
 for phase,rr in plan.items():
  metrics[phase]={}
  for name,t in tok.items():
   groups=collections.defaultdict(collections.Counter)
   for r in rr:
    pieces=[r["text"]] if phase=="cpt" else [r["prompt"],r["target"]]
    ids=[t.encode(s,add_special_tokens=False).ids for s in pieces];assert all(ids)
    assert all(t.decode(z,skip_special_tokens=False)==s for z,s in zip(ids,pieces)),(phase,name,r["id"])
    n=sum(map(len,ids));g=groups[r["language"]];g["rows"]+=1;g["bytes"]+=sum(len(s.encode()) for s in pieces);g["tokens"]+=n;g["maxTokens"]=max(g["maxTokens"],n)
    if phase=="sft":g["targetTokens"]+=len(ids[-1]);assert n<=2048
    # Count bounded CLM windows with one-token overlap; no cross-row concatenation.
    else:g["causalWindows256"]+=max(1,(n-2+254)//255)
    audits.append({"phase":phase,"route":name,"id":r["id"],"language":r["language"],"pieceSha256":[sha(s.encode()) for s in pieces],"tokenCounts":list(map(len,ids)),"exactRoundTrip":True})
   metrics[phase][name]={k:dict(v) for k,v in groups.items()}
  for lang,v in metrics[phase]["original"].items():
   z=metrics[phase]["extended"][lang];assert v["rows"]==z["rows"] and v["bytes"]==z["bytes"]
 # No third-party raw text in Git receipt; reconstruct from pinned source.
 data={"schema":"dh-r52-m130-language-train-plan/v1","status":"ACTUAL_PAIRED_TRAIN_DATA_COMPILED_NOT_FIT","referenceSha256":MANIFEST_SHA,"policySha256":POLICY_SHA,"sourcePins":{"wiki":sha(raw),"myDomain":m["domainSha256"],"replay":m["sourceReplaySha256"],"originalTokenizer":prior.sha(a.tokenizer),"extendedTokenizer":prior.sha(a.extended)},"counts":{"cptRows":306,"myWikiRows":186,"replayRows":120,"sftRows":180},"metrics":metrics,"audits":audits,"trainingUpdates":0,"heldout":"NOT_READ","limits":["Same source text exposure, different token counts. For future CPT, match raw text rows and report actual compute, use bounded causal windows and byte-normalized language loss; no training or recipe architecture selection in this compiler.","A1 task-only, A2 original tokenizer CPT then SFT, conditional A3 extended tokenizer CPT then same SFT. Final recipe must freeze exact optimizer/parameter groups/updates after A0; no claim of language improvement.","Original language replay is training text only; retention evaluation uses frozen original en/zh dev."]}
 (a.out/"receipt.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n");print(json.dumps({k:v for k,v in data.items() if k!="audits"},ensure_ascii=False),flush=True)
if __name__=="__main__":main()
