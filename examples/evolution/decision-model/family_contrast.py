"""Family-aware minibatches and bounded cross-context contrast objective.
Use only independently sealed train rows. Candidate identities, never slot order.
Both experiment arms run identical grouping, optimizer, schedule and random seeds.
"""
import collections, hashlib, json, math, random
import torch
import laya.train as t

def pair_key(row):
    s=json.loads(row["state"])
    return (s["decisionId"],row["family"],s["context"]["utterance"])

def eligible(a,b):
    return (pair_key(a)==pair_key(b) and a["state"]!=b["state"]
            and a["expected"]["choice"]!=b["expected"]["choice"]
            and a["questions"]==b["questions"])

def epoch_batches(rows,seed,epoch):
    # Choose disjoint pairs from each same-utterance family, rotate partner
    # selection across epochs. Preserve every row exactly once per epoch.
    rng=random.Random(seed+epoch)
    groups=collections.defaultdict(list)
    for i,row in enumerate(rows):groups[pair_key(row)].append(i)
    pairs=[];left=[]
    for ids in groups.values():
        ids=list(ids);rng.shuffle(ids)
        while ids:
            a=ids.pop();partners=[b for b in ids if eligible(rows[a],rows[b])]
            if partners:
                b=rng.choice(partners);ids.remove(b);pairs.append(([a,b],True))
            else:left.append(a)
    rng.shuffle(left)
    pairs.extend((left[i:i+2],False) for i in range(0,len(left),2))
    rng.shuffle(pairs)
    # Keep any singleton at end for the same accumulation semantics.
    pairs.sort(key=lambda x:len(x[0])!=2)
    assert sorted(i for ix,_ in pairs for i in ix)==list(range(len(rows)))
    return pairs

def contrast(logits,labels,slot_ids):
    # Difference of relative log odds for the two independently correct labels.
    # Candidate order can differ between rows. Softmax cancels in log-odds.
    a,b=labels
    assert a!=b and len(slot_ids)==2 and all(a in x and b in x for x in slot_ids)
    i,j=slot_ids
    separation=((logits[0,i.index(a)]-logits[0,i.index(b)])-
                (logits[1,j.index(a)]-logits[1,j.index(b)]))/2
    return torch.relu(1.0-separation)

def schedule(rows,config):
    assert config.micro_batch==2 and config.grad_accum==2 and config.epochs>0
    return [epoch_batches(rows,config.seed,e) for e in range(config.epochs)]

def train_family(model,tok,items,rows,config,device,max_len,head_max_len,weight):
    config.validate()
    assert weight in (0.0,.25) and not config.amp and config.loss=="soft-ce"
    assert not config.freeze_encoder and config.gradient_checkpointing
    assert len(items)==len(rows)
    plans=schedule(rows,config)
    model.encoder.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant":False})
    model.head_checkpointing=True
    model.to(device).train()
    groups=[{"params":[p for n,p in model.named_parameters() if n.startswith("encoder.") and p.requires_grad],"lr":config.encoder_lr},
            {"params":[p for n,p in model.named_parameters() if not n.startswith("encoder.") and p.requires_grad],"lr":config.head_lr}]
    opt=torch.optim.AdamW(groups,weight_decay=config.weight_decay)
    expected=sum(math.ceil(len(p)/config.grad_accum) for p in plans)
    sched=torch.optim.lr_scheduler.CosineAnnealingLR(opt,T_max=expected,eta_min=config.min_lr)
    params=[p for g in groups for p in g["params"]]
    torch.manual_seed(config.seed)
    rng=random.Random(config.seed);actual=0;history=[];records=[]
    for epoch,batches in enumerate(plans):
        opt.zero_grad(set_to_none=True);total=0.;ce_sum=0.;contrast_sum=0.;pair_count=0;positive=0;trace=[]
        for step,(indices,paired) in enumerate(batches):
            enc=[];slot_ids=[];labels=[]
            for i in indices:
                row=rows[i];it=items[i]
                ids=list(row["questions"]["choice"]["criteria"])
                assert len(ids)==3 and it["target"]==[float(x==row["expected"]["choice"]) for x in ids]
                order=t.draw_option_order(it,rng,config.shuffle_options)
                if order is None:order=list(range(len(ids)))
                encoded=t.encode_item(tok,it,max_len,head_max_len,order)
                slots=[ids[k] for k in order];label=row["expected"]["choice"]
                assert encoded["target"]==[float(x==label) for x in slots]
                enc.append(encoded);slot_ids.append(slots);labels.append(label)
            batch=t.collate_items([enc],tok.pad_token_id)
            logits=t._forward(model,batch,device,False,False)
            mask=batch["marker_mask"].to(device);target=batch["target"].to(device)
            ce=t.soft_ce_loss(logits,target,mask)
            aux=contrast(logits,labels,slot_ids) if paired else logits.new_zeros(())
            if paired:
                assert eligible(rows[indices[0]],rows[indices[1]])
                pair_count+=1;positive+=int(aux.detach().item()>0);contrast_sum+=aux.detach().item()
            loss=ce+weight*aux
            assert torch.isfinite(loss)
            win=min(config.grad_accum,len(batches)-(step//config.grad_accum)*config.grad_accum)
            (loss/win).backward()
            if (step+1)%config.grad_accum==0 or step+1==len(batches):
                torch.nn.utils.clip_grad_norm_(params,config.grad_clip,error_if_nonfinite=True)
                opt.step();sched.step();actual+=1
                print(json.dumps({"event":"TRAIN_UPDATE","planned":actual,"actual":actual,"applied":True,"scale_before":None,"scale_after":None,"lr":[g["lr"] for g in opt.param_groups]}),flush=True)
                opt.zero_grad(set_to_none=True)
            total+=loss.detach().item();ce_sum+=ce.detach().item()
            trace.append({"ids":[rows[i]["id"] for i in indices],"paired":paired,"slotIds":slot_ids})
        mean=total/len(batches);history.append(mean)
        records.append({"epoch":epoch+1,"batches":len(batches),"pairBatches":pair_count,"positiveHingeBatches":positive,"meanCE":ce_sum/len(batches),"meanContrastOnPairs":contrast_sum/max(1,pair_count),"batchTraceSha256":hashlib.sha256(json.dumps(trace,separators=(",",":")).encode()).hexdigest()})
        print(json.dumps({"event":"FAMILY_EPOCH",**records[-1]}),flush=True)
    assert actual==expected
    model.eval()
    return history,records
