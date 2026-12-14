from a02_verify_train_export import *
import copy
def selftest():
    o = ["f%02d" % i for i in range(48)]
    d = {"schema":"D1-train-export/v1","scopeId":SCOPE,"nestedFamilies":[24,48],"familyOrder":o,"pairwise":[],"candidateCosts":[]}
    def row(i, n, action=None):
        family = o[(i//n)*24 + (i % n)%24]
        r = {"family":family,"id":str(i),"features":{k:.5 for k in FIELDS},"label":0}
        if action:
            r["action"]=action
            r["features"].update({"action_"+a:int(a==action) for a in ACTIONS})
        return r
    d["binaryOutcome"]=[row(i,112) for i in range(224)]
    d["costRegression"]=[row(i,324,ACTIONS[i%3]) for i in range(648)]
    def raw(x):return json.dumps(x).encode()
    def sha(x):return hashlib.sha256(raw(x)).hexdigest()
    used=digest([r for r in d["binaryOutcome"] if r["family"] in set(o[:24])])
    assert verify(raw(d),sha(d),used)["admission"] is False
    checks=["valid fixture"]
    def reject(name, mutate, bad_sha=False, bad_used=False):
        x=copy.deepcopy(d)
        mutate(x)
        try: verify(raw(x),("0"*64 if bad_sha else sha(x)),("0"*64 if bad_used else used))
        except (ValueError,KeyError,TypeError):checks.append(name)
        else:raise AssertionError(name)
    reject("wrong bytes",lambda x:None,bad_sha=True)
    reject("wrong scope",lambda x:x.update(scopeId="other"))
    reject("family duplicate",lambda x:x["familyOrder"].__setitem__(1,x["familyOrder"][0]))
    reject("unknown family",lambda x:x["binaryOutcome"][0].update(family="other"))
    reject("duplicate row",lambda x:x["binaryOutcome"].__setitem__(1,x["binaryOutcome"][0]))
    reject("label leakage field",lambda x:x["binaryOutcome"][0]["features"].update(label=1))
    reject("bad action binding",lambda x:x["costRegression"][0]["features"].update(action_ASK=1))
    reject("wrong consumption",lambda x:None,bad_used=True)
    return checks

if __name__ == '__main__':
    print(json.dumps(selftest()))
