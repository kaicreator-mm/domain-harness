"""M134 train-only A3 input audit. No model load, training or dev/heldout read."""
import argparse, collections, hashlib, json, pathlib, sys
from tokenizers import Tokenizer
HERE=pathlib.Path(__file__).resolve().parent
C=HERE.parent/"r52-dm2-compact";sys.path.insert(0,str(C))
from integrated_technical import prompt_for
from formal_dev_runner import canon
def sha(x):return hashlib.sha256(x).hexdigest()
def read(p,pin):
 raw=p.read_bytes();assert sha(raw)==pin,(p,sha(raw),pin);return json.loads(raw)
def main():
 p=argparse.ArgumentParser()
 for k in ("old","extended","source","out"):p.add_argument("--"+k,type=pathlib.Path,required=True)
 a=p.parse_args()
 r=read(HERE/"m131-bounded-language-recipe.json","6f59f17a573d500474431214340858913274712be3e5dc3d73211bd5b89f84a3")
 plan=read(HERE/"m130-paired-train-plan.json",r["sourcePlan"]["sha256"])
 m=read(HERE/"m122-vocab-mapping.json","4f0063cd50340982cde0569894f9be81cf46725d7d2d4810a467d2392ed87cae")
 s=r["sourcePins"]
 assert sha(a.old.read_bytes())==s["originalTokenizer"] and sha(a.extended.read_bytes())==s["extendedTokenizer"]
 old=Tokenizer.from_file(str(a.old));new=Tokenizer.from_file(str(a.extended))
 O=m["oldLogicalTokens"];N=m["newRows"];assert O==100278 and N==128 and m["baseVocabularyRows"]-O==74
 assert old.get_vocab_size()==O and new.get_vocab_size()==O+N
 assert all(new.token_to_id(k)==v for k,v in old.get_vocab().items())
 assert [x["logicalId"] for x in m["newTokens"]]==list(range(O,O+N))
 for x in m["newTokens"]:
  assert new.token_to_id(x["text"])==x["logicalId"] and old.encode(x["text"],add_special_tokens=False).ids==x["oldIds"]
  assert all(0<=i<O for i in x["oldIds"])
 replay=read(C/"m113-compact-train.json",s["replay"]);my=read(HERE.parent/"r52-dm2-reference/my-train-reviewed.json",s["myDomain"])
 raw=a.source.read_bytes();assert sha(raw)==s["wiki"];wiki=[json.loads(x) for x in raw.splitlines()]
 assert len(wiki)==186 and len(replay)==120 and len(my)==60
 texts={x["id"]:x["text"] for x in wiki}
 texts.update({"replay:"+x["id"]:prompt_for(x["prompt"],[])+canon(x["completion"]) for x in replay})
 audit={(x["phase"],x["route"],x["id"]):x for x in plan["audits"]}
 counts={};coverage={};rowids=[]
 def add(phase,id,language,pieces):
  rowids.append((phase,id,language))
  for route,tok in (("original",old),("extended",new)):
   z=audit[phase,route,id];assert z["language"]==language and [sha(t.encode()) for t in pieces]==z["pieceSha256"]
   ids=[tok.encode(t,add_special_tokens=False).ids for t in pieces]
   assert all(tok.decode(v,skip_special_tokens=False)==t for v,t in zip(ids,pieces)) and list(map(len,ids))==z["tokenCounts"]
   if phase=="cpt":
    windows=[ids[0][k:k+256] for k in range(0,len(ids[0])-1,255)]
    inp=[i for w in windows for i in w[:-1]];target=[i for w in windows for i in w[1:]]
    assert len(target)==len(ids[0])-1
   else:
    assert len(ids[0])+len(ids[1])<=2048
    windows=[];inp=(ids[0]+ids[1])[:-1];target=ids[1]
   k=(phase,route,language);c=counts.setdefault(k,collections.Counter())
   c.update(rows=1,bytes=sum(len(t.encode()) for t in pieces),tokens=sum(map(len,ids)),windows=len(windows),targets=len(target),newInputOccurrences=sum(i>=O for i in inp),newTargetOccurrences=sum(i>=O for i in target))
   if route=="extended":
    v=coverage.setdefault((phase,language),[set(),set()]);v[0].update(i for i in inp if i>=O);v[1].update(i for i in target if i>=O)
 for x in r["cpt"]["rows"]:
  t=texts[x["id"]];assert sha(t.encode())==x["pieceSha256"];add("cpt",x["id"],x["language"],[t])
 for x in replay+my:add("sft",x["id"],x["prompt"]["language"],[prompt_for(x["prompt"],[]),canon(x["completion"])])
 assert len(rowids)==276 and len(set((p,i) for p,i,l in rowids))==276
 for phase in ("cpt","sft"):
  for lang in ("en","zh"):
   assert counts[phase,"original",lang]==counts[phase,"extended",lang]
   assert not coverage[phase,lang][0] and not coverage[phase,lang][1]
 for route in ("original","extended"):
  assert sum(c["tokens"] for (p,rr,l),c in counts.items() if p=="cpt" and rr==route)==r["cpt"]["counts"][route]["tokens"]
  assert sum(c["windows"] for (p,rr,l),c in counts.items() if p=="cpt" and rr==route)==r["cpt"]["counts"][route]["windows"]
 cov={f"{p}/{l}":{"inputDistinct":len(v[0]),"targetDistinct":len(v[1])} for (p,l),v in coverage.items()}
 allinput=set().union(*(v[0] for v in coverage.values()));alltarget=set().union(*(v[1] for v in coverage.values()))
 out={"schema":"dh-r52-m134-a3-train-preflight/v1","status":"ACTUAL_TRAIN_ONLY_TOKEN_AUDIT_PASS_NOT_FIT","sourcePins":s,"recipeSha256":sha((HERE/"m131-bounded-language-recipe.json").read_bytes()),"mappingSha256":sha((HERE/"m122-vocab-mapping.json").read_bytes()),"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"oldLogicalMappingPreserved":O,"newRows":N,"paddedRowsPreserved":74,"matchedRawRows":276,"actualEncodedRouteRows":552,"counts":{"/".join(k):dict(v) for k,v in sorted(counts.items())},"coverage":cov,"unionNewInputDistinct":len(allinput),"unionNewTargetDistinct":len(alltarget),"unseenNewTargetIds":sorted(set(range(O,O+N))-alltarget),"actualTrainingUpdates":0,"modelLoads":0,"devAccess":0,"heldout":"NOT_READ"}
 a.out.write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n");print(json.dumps(out,ensure_ascii=False))
if __name__=="__main__":main()
