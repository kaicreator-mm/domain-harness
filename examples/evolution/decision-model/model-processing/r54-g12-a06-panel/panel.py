import pathlib,sys,json,hashlib,csv,math
V=pathlib.Path.home()/".cache/domain-harness/v01110"
P=V/"r54-g12-a04-a05/attempt-01"
B=V/"r54-g12-a04-a05/bundle-01"
O=V/"r54-g12-a06-panel/attempt-01"
sys.path.insert(0,str(B))
import r54_gemma_a04_a05 as cap
rows=[
dict(id="T01",family="synthetic-key-1",split="train",user="Synthetic adapter codebook exercise. For opaque key RAV-17, return its assigned word and a period only.",answer="Cedar."),
dict(id="T02",family="synthetic-key-2",split="train",user="Synthetic adapter codebook exercise. For opaque key MEX-42, return its assigned word and a period only.",answer="Orbit."),
dict(id="T03",family="synthetic-key-3",split="train",user="Synthetic adapter codebook exercise. For opaque key JUT-63, return its assigned word and a period only.",answer="Quartz."),
dict(id="T04",family="synthetic-key-4",split="train",user="Synthetic adapter codebook exercise. For opaque key VOP-28, return its assigned word and a period only.",answer="Maple."),
dict(id="C01",family="synthetic-key-5",split="cal",user="Synthetic adapter codebook exercise. For opaque key ZEL-54, return its assigned word and a period only.",answer="Harbor."),
dict(id="C02",family="synthetic-key-6",split="cal",user="Synthetic adapter codebook exercise. For opaque key NIF-39, return its assigned word and a period only.",answer="Falcon.")]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def pins():
 r=json.loads((P/"receipt.json").read_text());assert r["status"]=="TECH_PASS"
 for n,h in r["files"].items(): assert sha(P/n)==h,n
 return r["files"]
if __name__=="__main__":
 if "--plan" in sys.argv:
  print(json.dumps({"rows":rows,"panelDigest":cap.digest(rows),"sourcePins":{n:sha(B/n) for n in ["r54_gemma_a04_a05.py","r54_gemma_compile.py","r54_native_gemma_bos.py"]},"captureBinarySHA256":pins()["capture"],"scriptSHA256":sha(pathlib.Path(__file__))}));sys.exit(0)
 pp=pins()
 cap.OUT=O;cap.ROWS=rows
 cap.build=lambda:P/"capture"
 sys.exit(cap.main())
