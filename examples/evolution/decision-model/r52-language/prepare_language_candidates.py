"""M121 train-only language adaptation preparation; no formal reference reader.
Pinned M120 monolingual and M113 domain train sources. No model fit.
"""
import argparse, pathlib, json, hashlib, collections, unicodedata
import regex
from tokenizers import Tokenizer, AddedToken
from myanmartools import ZawgyiDetector
WIKI_SHA="21bdf9138f8c5faa015f56c37dd1036216c50c983a50bdb77a1e8895e4ba2edc"
DOMAIN_SHA="cf4f5c52e775ccc63a82881082980eadab9a4d44fff07ee274f107e4cf190254"
TOKEN_SHA="18e309ad7f9c60037eaf26aca401a96128187cad2bdfa01a508dca7526bf6300"
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def write(p,x):p.write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
def load(p,pin):
 b=p.read_bytes();assert sha(b)==pin,str(p);return b
# Original train-only English families. Draft translations, not native-reviewed references.
QUESTIONS={
"L-headroom-1":"အတည်ပြုထားတဲ့ စာအုပ်တွေ ဝယ်ပြီးရင် ထုပ်ပိုးစရိတ်အတွက် ငွေဘယ်လောက်ကျန်မလဲ။",
"L-headroom-3":"ပို့ဆောင်ခအတွက် မသုံးရသေးတဲ့ငွေကို သီးသန့်ဖယ်ထားချင်တယ်။ ဘယ်လောက်ဖယ်ထားနိုင်မလဲ။",
"L-delta-2":"မူလစာအုပ်အစုနဲ့ ပြင်ဆင်ထားတဲ့အစုကို နှိုင်းယှဉ်ပြီး ကုန်ကျစရိတ် ဘယ်လိုပြောင်းလဲသွားသလဲ ရှင်းပြပါ။",
"L-delta-4":"အတည်ပြုထားတဲ့ ပမာဏအများနဲ့ အနည်းကို နှိုင်းယှဉ်ရင် ဘယ်လောက်ပိုကုန်မလဲ။",
"L-margin-1":"ဒီသီးခြားတောင်းဆိုချက်တွေထဲက ဘယ်တစ်ခုမှာ အသုံးမပြုရသေးတဲ့ ဘတ်ဂျက် ပိုကျန်မလဲ။ ကွာခြားချက်ကို ရှင်းပြပါ။",
"L-margin-3":"စာအုပ်ဈေးသက်သာတာကိုပဲ မကြည့်ဘဲ ကျန်တဲ့ဘတ်ဂျက်ပေါ်မူတည်ပြီး ရွေးပါ။",
"L-one-rejected-2":"ဘယ်ရွေးချယ်မှုကို ဘတ်ဂျက်အကြိုတွက်ချက်နိုင်ပြီး ဘယ်တစ်ခုကို ငြင်းပယ်ထားလဲ ရှင်းပြပါ။ ငြင်းပယ်ထားတဲ့ ဈေးနှုန်းကို မခန့်မှန်းပါနဲ့။",
"L-one-rejected-4":"အတည်ပြုချက်မှတ်စုအတွက် ဘတ်ဂျက်အတွင်း အကြိုတွက်ချက်နိုင်တဲ့ တောင်းဆိုချက်နဲ့ သတ်မှတ်ချက်ကျော်လွန်တဲ့ တောင်းဆိုချက်ကို ခွဲပြပါ။",
"L-both-rejected-1":"အတည်ပြုထားတဲ့ ရွေးချယ်မှုနှစ်ခုထဲက တစ်ခုခုက သက်ဆိုင်ရာဘတ်ဂျက်အတွင်း ဝင်ပါသလား။ မဝင်ရင် နောက်ထပ် ဘာလုပ်သင့်လဲ ရှင်းပြပါ။",
"L-both-rejected-3":"နှစ်ခုစလုံးရဲ့ ဘတ်ဂျက်အရ လုပ်ဆောင်နိုင်မှုအကြောင်း ဆုံးဖြတ်ချက်မှတ်စုတိုတစ်ခု ပြင်ဆင်ပါ။ ငြင်းပယ်ထားတဲ့ တောင်းဆိုချက်အတွက် ငွေပမာဏ မခန့်မှန်းပါနဲ့။",
"L-exact-limit-2":"အတည်ပြုထားတဲ့ စာအုပ်အစုအတွက် ဘတ်ဂျက်အကုန်သုံးရမလား၊ ငွေကျန်မလား။",
"L-exact-limit-4":"ဘဏ္ဍာရေးမှတ်စုမှာ ဘတ်ဂျက်အတိအကျကုန်တာနဲ့ ငွေကျန်တာကို ခွဲခြားဖော်ပြပါ။",
"L-focus-one-1":"ဒုတိယရွေးချယ်မှုကို အခု မကြည့်ပါနဲ့။ အတည်ပြုထားတဲ့ A အတွက် ကျန်တဲ့ဘတ်ဂျက်ကိုသာ ပြပါ။",
"L-focus-one-3":"A ရွေးချယ်မှုအကြောင်း ဆွေးနွေးနေတာပါ။ ဘတ်ဂျက်ဘယ်လောက်ကျန်လဲပဲ သိချင်ပါတယ်၊ နှိုင်းယှဉ်စရာမလိုပါဘူး။",
"L-clarify-2":"ဘယ်ရွေးချယ်မှုက အကောင်းဆုံးလဲ။ ကုန်ကျစရိတ်ကို ဦးစားပေးမလား၊ ကျန်တဲ့ဘတ်ဂျက်ကို ဦးစားပေးမလား မဆုံးဖြတ်ရသေးပါဘူး။",
"L-clarify-4":"ရွေးချယ်မှုတွေကို အကြံပေးပါ။ ဘာကို ဦးစားပေးရမလဲ မသတ်မှတ်ရသေးပါဘူး။"}
def explanation(p):
 f=p["observedQuoteFacts"];lines=[]
 for k,v in sorted(f.items()):
  if v["status"]=="COMPLETE":lines.append(f'{k}：အတည်ပြုထားသော ကုန်ကျစရိတ် {v["totalCents"]} ဆင့်၊ ကျန်ငွေ {v["remainingCents"]} ဆင့်။')
  else:
   assert v=={"status":"REJECT","reasonCode":"BOOK_OVER_BUDGET"}
   lines.append(f"{k}：ဘတ်ဂျက်ကျော်လွန်သဖြင့် ငြင်းပယ်ထားသည်။ အတည်ပြုထားသော ငွေပမာဏ မရှိပါ။")
 both=all(f.get(k,{}).get("status")=="COMPLETE" for k in ("A","B"))
 if p["focus"]=="increment" and both:
  n=f["B"]["totalCents"]-f["A"]["totalCents"];lines.append(f"A မှ B သို့ ပြောင်းလဲသော ကုန်ကျစရိတ်ကွာခြားချက် {n} ဆင့်။")
 if p["focus"]=="largerRemaining" and both:
  n=f["B"]["remainingCents"]-f["A"]["remainingCents"]
  lines.append(f"{'B' if n>0 else 'A'} တွင် ကျန်ငွေပိုများသည်။ ကွာခြားချက် {abs(n)} ဆင့်။" if n else "နှစ်ခုလုံးတွင် ကျန်ငွေတူညီသည်။")
 if p["focus"]=="budgetBoundary":
  v=next(iter(f.values()))
  if v["status"]=="COMPLETE":lines.append("ဘတ်ဂျက် အတိအကျကုန်သည်။" if v["remainingCents"]==0 else "ဘတ်ဂျက်ကျန်သေးသည်။")
 if p["focus"]=="feasibility" and all(v["status"]=="REJECT" for v in f.values()):lines.append("ပမာဏ သို့မဟုတ် ဘတ်ဂျက်ကို ပြန်လည်အတည်ပြုပါ။")
 return " ".join(lines)
def main():
 a=argparse.ArgumentParser()
 for n in ["wiki","domain","tokenizer","out"]:a.add_argument("--"+n,type=pathlib.Path,required=True)
 args=a.parse_args();out=args.out;out.mkdir(parents=True,exist_ok=False)
 wiki=[json.loads(s) for s in load(args.wiki,WIKI_SHA).splitlines()];domain=json.loads(load(args.domain,DOMAIN_SHA));load(args.tokenizer,TOKEN_SHA)
 assert len(wiki)==186 and len(domain)==120
 detector=ZawgyiDetector()
 # Technical sanity check against known script sequences; threshold is screening, not native certification.
 controls=[("Unicode","မြန်မာနိုင်ငံ"),("Zawgyi","ျမန္မာႏိုင္ငံ")]
 control=[{"type":k,"probability":float(detector.get_zawgyi_probability(s))} for k,s in controls]
 assert control[0]["probability"]<control[1]["probability"]
 quality=[];retained=[]
 for r in wiki:
  s=r["text"];assert sha(s.encode())==r["textSha256"] and unicodedata.normalize("NFC",s)==s
  p=float(detector.get_zawgyi_probability(s));assert 0<=p<=1
  decision="RETAIN_CANDIDATE" if p<.2 else "QUARANTINE_REVIEW"
  quality.append({"id":r["id"],"textSha256":r["textSha256"],"zawgyiProbability":p,"decision":decision})
  if decision=="RETAIN_CANDIDATE":retained.append(r)
 assert retained
 raw=out/"screened-train.jsonl";raw.write_text("".join(canon(r)+"\n" for r in retained),encoding="utf8")
 # Append only common Myanmar graphemes from retained TRAIN text. No evaluation data.
 original=Tokenizer.from_file(str(args.tokenizer));extended=Tokenizer.from_file(str(args.tokenizer))
 old=original.get_vocab();freq=collections.Counter()
 for r in retained:
  freq.update(g for g in regex.findall(r"\X",r["text"]) if len(g)>=2 and all(regex.fullmatch(r"\p{Script=Myanmar}|\p{M}",c) for c in g))
 options=[(g,n) for g,n in sorted(freq.items(),key=lambda x:(-x[1],x[0])) if n>=10 and g not in old and len(original.encode(g,add_special_tokens=False).ids)>1][:128]
 count=extended.add_tokens([AddedToken(g,normalized=False,single_word=False,lstrip=False,rstrip=False) for g,n in options]);assert count==len(options)
 assert all(extended.token_to_id(k)==v for k,v in old.items())
 newids=[extended.token_to_id(g) for g,n in options];assert min(newids,default=len(old))>=len(old)
 def measurement(texts):
  rows=[]
  for s in texts:
   x=original.encode(s,add_special_tokens=False).ids;y=extended.encode(s,add_special_tokens=False).ids
   rows.append((len(x),len(y),original.decode(x,skip_special_tokens=False)==s,extended.decode(y,skip_special_tokens=False)==s,x==y))
  return {"rows":len(rows),"originalTokens":sum(x[0] for x in rows),"extendedTokens":sum(x[1] for x in rows),"originalRoundtrip":sum(x[2] for x in rows),"extendedRoundtrip":sum(x[3] for x in rows),"unchangedIDs":sum(x[4] for x in rows)}
 mm=measurement([r["text"] for r in retained])
 # Retention train material is the same M113 en/zh rows; no retention-quality claims.
 replay={}
 for lang in ("en","zh"):
  rr=[r for r in domain if r["prompt"]["language"]==lang]
  replay[lang]=measurement([canon({"input":r["prompt"],"output":r["completion"]}) for r in rr])
 vocab=out/"extended-tokenizer.json";extended.save(str(vocab));reloaded=Tokenizer.from_file(str(vocab))
 assert reloaded.get_vocab()==extended.get_vocab()
 assert all(reloaded.encode(r["text"],add_special_tokens=False).ids==extended.encode(r["text"],add_special_tokens=False).ids for r in retained)
 candidates=[]
 for r in domain:
  p=r["prompt"]
  if p["language"]!="en":continue
  assert r["family"] in QUESTIONS
  q=dict(p);q["language"]="my";q["question"]=QUESTIONS[r["family"]]
  target=r["completion"] if r["stage"]=="PROPOSE" else {"focus":p["focus"],"explanation":explanation(q)}
  candidates.append({"id":"my:"+r["id"],"family":r["family"],"sourceId":r["id"],"sourceSha256":sha(canon(r).encode()),"stage":r["stage"],"prompt":q,"completion":target,"status":"DRAFT_NATIVE_REVIEW_REQUIRED"})
 assert len(candidates)==60 and len({r["family"] for r in candidates})==16
 src={r["id"]:r for r in domain}
 for r in candidates:
  original_row=src[r["sourceId"]];assert r["family"]==original_row["family"]
  assert r["prompt"]["language"]=="my" and r["prompt"]["stage"]==r["stage"]
  if r["stage"]=="PROPOSE":assert r["completion"]==original_row["completion"] and "observedQuoteFacts" not in r["prompt"]
  else:assert r["prompt"]["observedQuoteFacts"]==original_row["prompt"]["observedQuoteFacts"]
 write(out/"quality.json",quality);write(out/"vocab-candidates.json",[{"text":g,"frequency":n,"oldIds":original.encode(g,add_special_tokens=False).ids,"newId":extended.token_to_id(g)} for g,n in options])
 write(out/"my-domain-drafts.json",candidates)
 write(out/"retention-source.json",{"sourceSha256":DOMAIN_SHA,"rows":[{"id":r["id"],"family":r["family"],"language":r["prompt"]["language"],"stage":r["stage"],"sourceSha256":sha(canon(r).encode())} for r in domain],"status":"ORIGINAL_TRAIN_REPLAY_ONLY_NOT_RETENTION_REFERENCE"})
 result={"schema":"dh-r52-m121-language-preparation/v1","status":"ACTUAL_SCREEN_AND_TOKENIZER_CANDIDATE_DOMAIN_DRAFTS_REFERENCE_PENDING","sourcePins":{"wiki":WIKI_SHA,"domain":DOMAIN_SHA,"tokenizer":TOKEN_SHA},"detector":{"package":"myanmartools==1.2.1","wheelSha256":"49ba5572a6d12fb3e182658eb9709e867393946cb96cbec3fee867cac2aeafa7","threshold":.2,"controls":control,"retained":len(retained),"quarantined":len(wiki)-len(retained),"retainedFamilies":len({r["family"] for r in retained}),"screenedSha256":sha(raw.read_bytes())},"vocabulary":{"added":count,"oldIdsPreserved":len(old),"roundtripAndSourceRetentionPass":mm["extendedRoundtrip"]==len(retained) and all(v["unchangedIDs"]==v["rows"] for v in replay.values()),"target":mm,"retentionTrain":replay,"reloadExact":True,"tokenizerSha256":sha(vocab.read_bytes()),"modelEmbeddingResize":"NOT_RUN","status":"TOKENIZER_ONLY_NOT_ADMITTED"},"domain":{"draftRows":len(candidates),"families":16,"stages":dict(collections.Counter(r["stage"] for r in candidates)),"sourceTrainReplayRows":len(domain),"nativeReview":"PENDING","newToolCalls":0},"files":{n:sha((out/n).read_bytes()) for n in ["quality.json","vocab-candidates.json","my-domain-drafts.json","retention-source.json"]},"formalFit":0,"referenceAccess":"NONE","independentReference":"PENDING","limits":["Zawgyi model is probabilistic; controls and threshold do not certify Burmese semantic quality. No silent conversion.","Vocabulary test on its training text only; no generalization or model embedding update. Added tokens may alter mixed-script segmentation.","Burmese questions and factual templates are authored drafts, source semantics and language require native review. Reused facts only, no new native calls. Not formal compact scope expansion.","Source language replay is original train material, not independent retention evaluation. No formal fit or qualification."]}
 write(out/"receipt.json",result);print(json.dumps(result,ensure_ascii=False),flush=True)
if __name__=="__main__":main()
