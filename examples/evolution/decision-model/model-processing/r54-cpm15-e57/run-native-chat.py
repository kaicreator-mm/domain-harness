"""Native common-chat CPU vocabulary-only witness. No HTTP server, GPU, generation or fit."""
import os, pathlib, json, subprocess, hashlib, sys
from r54_neutral_compile import ROWS,compile_rows,require
import m154_runtime as rt
HERE=pathlib.Path(__file__).resolve().parent
OUT=rt.V/"r54-cpm15-e58-native-chat"
VOC=rt.V/"r54-cpm15-vocab/attempt-01"
S=rt.R/"llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1"
sha=rt.file_sha
def main():
 require(not OUT.exists(),"EXISTS")
 pins=rt.verified_assets(rt.M/"acquire-03.json",rt.R/"build-01.json")
 require(sha(S/"common/chat.cpp")=="d48cb80799e544df95bdb7465e19f96af2d280c454623b367ac8a722ad38d3db","CHAT_SOURCE")
 require(sha(VOC/"receipt.json")=="4e9efe1d04c4e1c0940a2898996c2e2f877cd12156998dd9f315399bec068088","VOCAB_PIN")
 prev=json.loads((VOC/"receipt.json").read_bytes());require(all(sha(VOC/k)==v for k,v in prev["files"].items()),"VOCAB_ARTIFACTS")
 h=json.loads((HERE/"m158-attempt2-technical-receipt.json").read_bytes());require(all(h[k]==v for k,v in pins.items()),"PERF_PINS")
 OUT.mkdir()
 manifest=[]
 for row in ROWS:
  rid=row["id"];u=OUT/(rid+".user");a=OUT/(rid+".answer");u.write_text(row["user"]);a.write_text(row["answer"]);manifest.append(f"{rid} {u} {a}")
 short="Return a short response confirming this technical text-generation test."
 for i,q in enumerate([short,("A technical capacity check uses repeated neutral sentences with no external actions. "*190)+"\n"+short]):
  rid="perf"+str(i);u=OUT/(rid+".user");u.write_text(q);manifest.append(f"{rid} {u} -")
 (OUT/"manifest.txt").write_text("\n".join(manifest)+"\n")
 lib=rt.SERVER.parent;env={**os.environ,"CUDA_VISIBLE_DEVICES":"","LD_LIBRARY_PATH":str(lib)+":"+str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64")}
 common=lib/"libllama-common.so"
 libraries=json.loads((rt.R/"linkage-01.json").read_bytes())["librarySha256"];require(str(common.resolve()) in {str(pathlib.Path(k).resolve()) for k in libraries},"COMMON_LINKAGE")
 cmd=["g++","-std=c++17","-O2","-I"+str(S/"include"),"-I"+str(S/"ggml/include"),"-I"+str(S/"common"),"-I"+str(S/"vendor"),str(HERE/"native-chat.cpp"),"-L"+str(lib),"-Wl,-rpath,"+str(lib),"-lllama-common","-lllama","-lggml","-lggml-base","-o",str(OUT/"probe")]
 rt.atomic(OUT/"compile-args.json",cmd)
 with (OUT/"build.log").open("wb") as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,env=env,check=True,timeout=45)
 ldd=subprocess.check_output(["ldd",str(OUT/"probe")],env=env,text=True,timeout=15);(OUT/"ldd.txt").write_text(ldd);require("not found" not in ldd and "libllama-common" in ldd,"LINK")
 with (OUT/"native.log").open("wb") as f:subprocess.run([str(OUT/"probe"),str(rt.MODEL),str(OUT/"manifest.txt"),str(OUT)],stdout=f,stderr=subprocess.STDOUT,env=env,check=True,timeout=45)
 log=(OUT/"native.log").read_text(errors="replace");require("vocab only - skipping tensors" in log and "NATIVE_COMMON_CHAT_ROWS=8" in log,"VOCAB_ONLY")
 def ids(rid,stage,mode):return [int(x) for x in (OUT/(rid+"."+stage+"."+mode)).read_text().splitlines()]
 native=json.loads((VOC/"native-tokens.json").read_bytes());observed={};perf=[]
 for row in ROWS:
  rid=row["id"];a={}
  for stage in ["prompt","full","history"]:
   raw=(OUT/(rid+"."+stage+".render")).read_text();explicit=(VOC/(rid+"."+stage)).read_text()
   require(explicit.startswith("<s>") and raw==explicit[3:],"BOS_ONLY_BYTES:"+rid+":"+stage)
   auto,bare=ids(rid,stage,"auto"),ids(rid,stage,"bare");require(auto==[0]+bare and auto.count(0)==1,"AUTO_BOS:"+rid+":"+stage);a[stage]=auto
  require(a["prompt"]==native[rid]["prompt"] and a["full"]==native[rid]["full"] and a["history"]==a["full"]+[220] and a["full"][-1]==130073,"TOKEN_PARITY:"+rid);observed[rid]={"prompt":a["prompt"],"full":a["full"]}
 for i in range(2):
  rid="perf"+str(i);auto,bare=ids(rid,"prompt","auto"),ids(rid,"prompt","bare");require(auto==[0]+bare and len(auto)==h["probes"][i]["usage"]["prompt_tokens"],"PERF_COUNT")
  perf.append({"promptTokens":len(auto),"historicalTimings":h["probes"][i]["timings"]})
 compiled=compile_rows(ROWS,observed,set(prev["eogIds"]));require(compiled==json.loads((VOC/"compiled.json").read_bytes()),"COMPILED_PARITY")
 rt.atomic(OUT/"native-tokens.json",observed);rt.atomic(OUT/"compiled.json",compiled)
 result={"status":"PASS_SCOPED_NATIVE_COMMON_CHAT_VOCAB_ONLY","pins":pins,"commonLibrarySHA256":sha(common),"chatSourceSHA256":sha(S/"common/chat.cpp"),"rows":6,"renderComparisons":18,"autoBareComparisons":20,"assistantTargets":compiled["targetCount"],"perfCounts":perf,"compiledSHA256":sha(OUT/"compiled.json"),"rawFiles":{p.name:sha(p) for p in sorted(OUT.iterdir()) if p.is_file()},"gpu":"NOT_RUN","serverHTTP":"NOT_RUN","newGeneration":0,"newFit":0,"qualification":"NOT_QUALIFIED","heldout":"NOT_READ"}
 rt.atomic(OUT/"receipt.json",result);print(json.dumps(result),flush=True)
if __name__=="__main__":main()
