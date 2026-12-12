"""Legal-action train projection. Technical fixture only; formal source remains gated."""
import math
def need(ok,msg):
    if not ok: raise ValueError(msg)
def legal(v,flags,actions):
    f,a=v[flags["force"]],v[flags["available"]]
    return [actions["intervene"] if a else actions["ask"]] if f else [actions["continue"],*([actions["intervene"]] if a else []),actions["ask"]]
def project_legal(c,d,fields,digest):
    need(c["source"]=="TECHNICAL_LEGAL_QUEUE_FIXTURE" and c["scopeId"]=="dm1.technical.queue-legal-allocation/v1","technical authority")
    need(c["recipe"]=="tree-cost" and c["fields"]==["backlog","arrivalRate","serviceCapacity","retryPressure"] and c["flags"]=={"force":"overload","available":"workerAvailable"} and c["actions"]=={"continue":"HOLD","intervene":"ADD_WORKER","ask":"DEFER"} and c["costs"]=={"adverse":8,"intervene":1.5,"ask":3.2},"queue contract")
    need(set(d)=={"schema","scopeId","familyOrder","states"} and d["schema"]=="dm1-technical-legal-queue/v1" and d["scopeId"]==c["scopeId"],"source schema")
    return project_legal_states(c,d,fields,digest,12.5)

def project_legal_states(c,d,fields,digest,loss_cap):
    fam=d["familyOrder"];need(isinstance(fam,list) and all(isinstance(f,str) and f for f in fam) and len(fam)==len(set(fam))==48,"families")
    states=d["states"];need(isinstance(states,list) and len(states)==240,"state count")
    ids=set();counts={f:0 for f in fam};used=[];forced=0;excluded=0
    acts=[c["actions"][k] for k in ("continue","intervene","ask")]
    for z in states:
        need(set(z)=={"id","family","visible","costs"} and isinstance(z["id"],str) and z["id"] and z["id"] not in ids and z["family"] in counts,"state binding")
        ids.add(z["id"]);counts[z["family"]]+=1;v=z["visible"]
        need(set(v)==set(c["fields"]+list(c["flags"].values())) and all(type(v[k]) is bool for k in c["flags"].values()),"visible schema")
        need(all(type(v[k]) in (int,float) and math.isfinite(v[k]) and 0<=v[k]<=1 for k in c["fields"]),"feature range")
        mask=legal(v,c["flags"],c["actions"]);cost=z["costs"]
        need(set(cost)==set(mask),"legal cost rows exact")
        need(all(type(x) in (int,float) and math.isfinite(x) and 0<=x<=loss_cap for x in cost.values()),"cost bounds")
        if z["family"] not in fam[:c["families"]]:continue
        if len(mask)==1:
            forced+=1;excluded+=len(cost);continue
        for a in acts:
            if a in mask:
                x=[v[k] for k in c["fields"]]+[int(k==a) for k in acts]
                need(len(x)==len(fields),"projection")
                used.append({"family":z["family"],"id":z["id"],"action":a,"x":x,"y":cost[a]})
    need(set(counts.values())=={5} and used and set(r["family"] for r in used)==set(fam[:c["families"]]),"family coverage")
    return [{"x":r["x"],"y":r["y"]} for r in used],digest(used),{"status":"TECHNICAL_ONLY_NOT_SEALED","projection":"LEGAL_RESIDUAL_ACTIONS_ONLY","sourceStates":5*c["families"],"nativeForcedStatesExcluded":forced,"forcedCostRowsExcluded":excluded,"actualTrainRows":len(used)}
