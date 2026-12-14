"""M02-LA train-source preparation. No evaluation/heldout data reader.
Source: Wikimedia Wikipedia 20231101.my, original article attribution retained.
Only training-source candidate; not a native-language reference seal.
"""
import argparse, pathlib, json, hashlib, unicodedata, collections, re
import pyarrow.parquet as pq
import regex
from tokenizers import Tokenizer
REV="b04c8d1ceb2f5cd4588862100d08de323dccfbaa"
DATA_SHA="9ff335e1683101cf70a0861fb3540772497907d423c2c6a0ae18f3555b643d18"
SOURCE="https://huggingface.co/datasets/wikimedia/wikipedia/resolve/"+REV+"/20231101.my/train-00000-of-00001.parquet"
LICENSE={"datasetCard":"https://huggingface.co/datasets/wikimedia/wikipedia/blob/"+REV+"/README.md","declared":["CC-BY-SA-3.0","GFDL"],"attribution":"Original Wikipedia contributors; article URL and ID retained per row; extracted/normalized paragraphs are modified. Preserve source notice and applicable license on redistribution.","licenseUrl":"https://creativecommons.org/licenses/by-sa/3.0/","scope":"text source only; no blanket model redistribution determination"}
MODELS=[
 ("Olmicro","allenai--olmicro-275m-base","04437a6ce781aa9fbd3063f74d372cf7e1999c06","18e309ad7f9c60037eaf26aca401a96128187cad2bdfa01a508dca7526bf6300"),
 ("Qwen3.5","Qwen--Qwen3.5-0.8B-Base","dc7cdfe2ee4154fa7e30f5b51ca41bfa40174e68","fe000e3ed39ed12b8d2481d527d44f93c65d37e87645d2dcc80d1bf9d50d2927"),
 ("Gemma4","google--gemma-4-E2B","433813a669639fd7eaa83155828e9000ed357d53","9cad58a1ba9824a35574be51e8c9dcc2164a662cdfe56b1b008e06a231f80f0b")]
def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
 return h.hexdigest()
def canonical(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def write(p,v):p.write_text(json.dumps(v,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
def prepare(src,out,token_root):
 assert file_sha(src)==DATA_SHA,"SOURCE_HASH"
 pf=pq.ParquetFile(src);assert set(["id","url","title","text"]).issubset(pf.schema.names)
 # Hash order on article ID, not language labels/metrics; bounded 128 source article families.
 articles=[];ids=set()
 for batch in pf.iter_batches(batch_size=512,columns=["id","url","title","text"]):
  for r in batch.to_pylist():
   ident=str(r["id"]);assert ident not in ids;ids.add(ident)
   articles.append((sha(("M02-LA-v1:"+ident).encode()),ident,r["url"],r["title"]))
 assert len(ids)==pf.metadata.num_rows
 scanned_articles=len(ids)
 selected={x[1] for x in sorted(articles)[:512]};metadata={x[1]:x for x in articles if x[1] in selected}
 texts={}
 for batch in pf.iter_batches(batch_size=512,columns=["id","text"]):
  for r in batch.to_pylist():
   if str(r["id"]) in selected:texts[str(r["id"])]=r["text"]
 rows=[];seen=set();used=set();counts=collections.Counter();nfc_changed=0
 for ident in sorted(selected,key=lambda x:metadata[x][0]):
  if len(used)>=128:break
  rank,_,url,title=metadata[ident];assert url.startswith("https://my.wikipedia.org/") or url.startswith("http://my.wikipedia.org/")
  accepted=0
  for i,raw in enumerate(texts[ident].splitlines()):
   if accepted>=3:break
   s=unicodedata.normalize("NFC",raw.strip())
   # Do not silently convert Zawgyi or claim that script checks prove natural Burmese.
   if not 120<=len(s.encode("utf8"))<=2400:counts["length"]+=1;continue
   if any(unicodedata.category(ch) in ("Cc","Cs","Co","Cf") for ch in s):counts["control_or_format"]+=1;continue
   letters=regex.findall(r"\p{L}",s);my=[x for x in letters if regex.fullmatch(r"\p{Script=Myanmar}",x)]
   if len(my)<30 or len(my)/max(1,len(letters))<.65:counts["script"]+=1;continue
   digest=sha(s.encode("utf8"))
   if digest in seen:counts["duplicate"]+=1;continue
   seen.add(digest);used.add(ident);accepted+=1;nfc_changed+=int(raw.strip()!=s)
   rows.append({"id":ident+":"+str(i),"family":"wiki-my:"+ident,"sourceArticleId":ident,"articleUrl":url,"articleTitle":title,"paragraphIndex":i,"rawParagraphSha256":sha(raw.encode("utf8")),"textSha256":digest,"text":s,"split":"TRAIN_CANDIDATE_ONLY"})
 assert len(used)==128 and len(rows)>=128
 raw=out/"train-candidate.jsonl"
 with raw.open("w",encoding="utf8") as f:
  for row in rows:f.write(canonical(row)+"\n")
 # Text stays in durable source cache. Public project metadata contains provenance/hashes, not copied article text.
 meta=[{k:v for k,v in row.items() if k!="text"} for row in rows];write(out/"provenance.json",meta)
 metrics={}
 for name,repo,rev,digest in MODELS:
  path=token_root/repo/rev/"tokenizer.json";assert file_sha(path)==digest
  tok=Tokenizer.from_file(str(path));unk=tok.get_vocab().get("[UNK]",tok.get_vocab().get("<unk>"))
  stats=[];total=collections.Counter()
  for row in rows:
   s=row["text"];token_ids=tok.encode(s,add_special_tokens=False).ids;dec=tok.decode(token_ids,skip_special_tokens=False)
   v={"id":row["id"],"tokens":len(token_ids),"utf8Bytes":len(s.encode()),"graphemes":len(regex.findall(r"\X",s)),"unknown":sum(x==unk for x in token_ids),"exactRoundTrip":dec==s}
   stats.append(v);total.update({k:v[k] for k in ["tokens","utf8Bytes","graphemes","unknown","exactRoundTrip"]})
  lens=sorted(x["tokens"] for x in stats)
  metrics[name]={"repo":repo.replace("--","/"),"revision":rev,"tokenizerSha256":digest,"vocabSize":tok.get_vocab_size(),"rows":len(rows),**dict(total),"tokensPerGrapheme":total["tokens"]/total["graphemes"],"bytesPerToken":total["utf8Bytes"]/total["tokens"],"maxTokens":max(lens),"p95Tokens":lens[(95*len(lens)+99)//100-1],"over1024":sum(x>1024 for x in lens),"rowMetrics":stats}
 # Train-only grapheme frequency inventory, not added tokens or linguistic segmentation.
 grams=collections.Counter()
 for row in rows:
  for g in regex.findall(r"\X",row["text"]):
   if regex.search(r"\p{Script=Myanmar}",g):grams[g]+=1
 inventory=[{"grapheme":g,"count":n} for g,n in sorted(grams.items(),key=lambda x:(-x[1],x[0]))[:256]]
 write(out/"train-grapheme-inventory.json",inventory)
 result={"schema":"dh-r52-m120-language-source/v1","status":"ACTUAL_TRAIN_SOURCE_CANDIDATE_AND_TOKENIZER_COMPARISON_REFERENCE_PENDING","source":{"url":SOURCE,"revision":REV,"sha256":DATA_SHA,"bytes":src.stat().st_size,"rows":pf.metadata.num_rows,"license":LICENSE},"selection":{"hashRule":"SHA256(M02-LA-v1:articleId), first 512 then first 128 qualifying families, max 3 eligible paragraphs/article","sourceArticlesScanned":scanned_articles,"candidateArticles":len(selected),"acceptedFamilies":len(used),"rows":len(rows),"nfcChanged":nfc_changed,"rejectedParagraphs":dict(counts),"duplicateText":0,"unicodePolicy":"NFC; script ratio and format/control filter only; not Zawgyi detection or native semantic validation","split":"TRAIN_CANDIDATE_ONLY","evaluationAccess":"NONE"},"trainSha256":file_sha(raw),"trainBytes":raw.stat().st_size,"provenanceSha256":file_sha(out/"provenance.json"),"graphemeInventorySha256":file_sha(out/"train-grapheme-inventory.json"),"metrics":metrics,"independentReference":"PENDING","formalTraining":"NOT_AUTHORIZED","limits":["Public monolingual encyclopedic train candidate, not balanced language/domain instruction corpus, no native review or independent evaluation.","No verified disjointness with pretraining of candidate foundations, not suitable as heldout.","R14 exact cached tokenizer assets only; no new model inference, vocabulary modification, adaptation or qualification.","Independent native-language/domain/retention reference, source-language replay and matched task adaptation still required. Verify Unicode/Zawgyi and linguistic quality before formal use."]}
 write(out/"receipt.json",result);print(json.dumps({**result,"metrics":{k:{x:y for x,y in v.items() if x!="rowMetrics"} for k,v in metrics.items()}},ensure_ascii=False),flush=True)
def main():
 p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);p.add_argument("--token-root",type=pathlib.Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);prepare(a.source,a.out,a.token_root)
if __name__=="__main__":main()
