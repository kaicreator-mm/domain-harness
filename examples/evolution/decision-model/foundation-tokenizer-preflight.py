"""Cheap immutable foundation preflight; downloads tokenizer/config only, never executes model code."""
import concurrent.futures, hashlib, json, pathlib, sys, time
import requests, regex
from tokenizers import Tokenizer
from transformers import CONFIG_MAPPING

def sha(b):return hashlib.sha256(b).hexdigest()
def get(url):
    r=requests.get(url,timeout=40);r.raise_for_status();return r.content
def save(path,b):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():assert path.read_bytes()==b
    else:path.write_bytes(b)
def main():
    root=pathlib.Path(sys.argv[1]);rows=json.loads((root/"metadata.json").read_bytes())
    # Authored diagnostic strings, not native-reviewed language or decision labels.
    probes={"en":["Please show the total price for four books.","Use the current workshop calendar, not the hypothetical one.","Yes, choose the other option.","The request is unclear; ask for confirmation."],
    "zh":["请计算四本书的总价。","按当前正式日历排程，不使用假设日历。","好的，改选另一项。","请求含义不明确，请先确认。"],
    "my":["စာအုပ်လေးအုပ်ရဲ့ စုစုပေါင်းဈေးနှုန်းကို ပြပေးပါ။","လက်ရှိ အချိန်ဇယားကို အသုံးပြုပါ။","ဟုတ်ကဲ့၊ နောက်တစ်ခုကို ရွေးပါ။","မရှင်းလင်းသေးပါက ပြန်မေးပါ။"],
    "mixed":["စာအုပ် ISBN 9780306406157 — quantity 4","维修 repair — ပြုပြင်ခြင်း — ၂၀၂၆-12-05"]}
    ids={"allenai/olmicro-275m-base","Qwen/Qwen3.5-0.8B-Base","inclusionAI/Ling-3.0-tiny-base","google/gemma-4-E2B","jhu-clsp/mmBERT-small"}
    def probe(d):
        c=d["config"];rev=d["revision"];repo=d["id"];p=root/"tokenizers"/repo.replace("/","--")/rev
        files={}
        try:
            for name in ["tokenizer.json","tokenizer_config.json"]:
                b=get(f"https://huggingface.co/{repo}/resolve/{rev}/{name}");save(p/name,b);files[name]={"sha256":sha(b),"bytes":len(b)}
            tok=Tokenizer.from_file(str(p/"tokenizer.json"));unknown=tok.get_vocab().get("[UNK]",tok.get_vocab().get("<unk>"))
            results={}
            for lang,ss in probes.items():
                a=[]
                for s in ss:
                    enc=tok.encode(s,add_special_tokens=False);dec=tok.decode(enc.ids,skip_special_tokens=False)
                    a.append({"text":s,"tokens":len(enc.ids),"utf8Bytes":len(s.encode()),"graphemes":len(regex.findall(r"\X",s)),"unknown":sum(i==unknown for i in enc.ids),"exactRoundTrip":dec==s,"decoded":dec if dec!=s else None})
                n=sum(x["tokens"] for x in a);g=sum(x["graphemes"] for x in a);b=sum(x["utf8Bytes"] for x in a)
                results[lang]={"tokens":n,"graphemes":g,"bytes":b,"tokensPerGrapheme":n/g,"bytesPerToken":b/n,"unknown":sum(x["unknown"] for x in a),"exactRoundTrip":sum(x["exactRoundTrip"] for x in a),"rows":a}
            return {"id":repo,"revision":rev,"status":"TOKENIZER_PROBE_COMPLETE_NOT_LANGUAGE_QUALIFIED","nativeConfig":c["model_type"] in CONFIG_MAPPING,"files":files,"vocabSize":tok.get_vocab_size(),"languages":results}
        except Exception as e:return {"id":repo,"revision":rev,"status":"TOKENIZER_PROBE_BLOCKED","error":str(e),"files":files}
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:out=list(ex.map(probe,[d for d in rows if d["id"] in ids]))
    report={"schema":"dh-foundation-tokenizer-preflight/v1","scope":"14 authored diagnostic strings only; exact raw tokenizer round trip, not corpus benchmark or linguistic evaluation","metadataSha256":sha((root/"metadata.json").read_bytes()),"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"probes":probes,"models":out}
    p=root/"tokenizer-report.json";save(p,(json.dumps(report,ensure_ascii=False,indent=2)+"\n").encode())
    for d in out:print(json.dumps({k:v for k,v in d.items() if k!="languages"}|{"languageSummary":{l:{k:v for k,v in x.items() if k!="rows"} for l,x in d.get("languages",{}).items()}},ensure_ascii=False))
    print("SHA256",sha(p.read_bytes()))
if __name__=="__main__":main()
