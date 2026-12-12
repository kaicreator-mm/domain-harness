"""New deterministic compositional author-synthetic train-only corpus.
No external datasets or previous evaluation inputs; labels defined by clause semantics.
"""
import hashlib,json,itertools,random,pathlib,sys,unicodedata
F=['availability','partial_quantity','shortfall','reservation_authority','stock_evidence','policy_evidence']
# Every pair is written to express one and only one requested field.
CLAUSES=[
[
('whether the requested quantity can be supplied in full','本次需求能否足量满足'),
('if the available stock covers the entire requested amount','现有库存能否覆盖整笔需求'),
('whether all requested units are fulfillable','所需全部数量是否可交付'),
('if the complete lot can be provided','能不能供应完整批量'),
('whether full fulfillment is feasible','能否全部履约'),
('whether the whole requested lot fits the confirmed supply','整笔需求是否在已确认供应能力内'),
('if one complete delivery is supported','是否支持一次足量交付'),
('whether the requested amount can be met without a split','能否不拆分就满足全部数量'),
('if there is enough stock for every requested unit','库存是否足以满足所有需求数量'),
('whether the full demand can be covered','全部需求是否能够覆盖'),
('if full supply is supported by the current snapshot','当前快照是否支持足量供应'),
('whether the entire requested volume is available','需求总量是否全部可用')
],
[
('the quantity that can be delivered now','目前能够交付的数量'),
('the fulfillable portion of the request','需求中可满足的部分数量'),
('how many units can be supplied at this point','当前可以供应多少件'),
('the deliverable amount from confirmed stock','依据已确认库存可交付多少'),
('the amount that could go out in the first delivery','首批能够交付的数量'),
('the supported partial shipment quantity','可支持的部分发货数量'),
('the units presently available for fulfillment','目前实际可满足的件数'),
('the amount we could provide even on a split delivery','即使拆单也能交付的数量'),
('how much of this request we can fulfill immediately','这笔需求现在能满足多少'),
('the quantity eligible to be reported as fulfillable','可报告为能履约的数量'),
('the part of the requested volume that can be supplied','需求总量中能够供应的部分'),
('the number of units deliverable from the current evidence','按当前证据可交付的件数')
],
[
('the quantity still unmet','尚未满足的数量'),
('the remaining shortage','剩余缺口'),
('how many additional units are needed','还需要补齐多少件'),
('the outstanding balance of the requested amount','需求数量中尚未满足的余额'),
('the deficit after accounting for supported supply','计入可支持供应后的缺口数量'),
('the number we would need to procure elsewhere','需要从别处补充的件数'),
('how much demand remains uncovered','仍有多少需求未覆盖'),
('the shortage that should be recorded','应该记录的短缺数量'),
('the units missing for full fulfillment','足量履约还缺的件数'),
('the remaining quantity to complete the request','完成需求仍需补齐多少'),
('the unmet amount for the follow-up purchase','后续采购所需的未满足数量'),
('the outstanding units rather than the total requested','未满足件数而不是总需求数量')
],
[
('whether a reservation has actually been authorized','预留是否真正获得授权'),
('if the goods are authorized to be held','是否已获准保留货品'),
('whether a hold has been granted separately from the lookup','查询之外是否单独获准预留'),
('the actual authorization status of a stock reservation','库存预留的实际授权状态'),
('if an allocation approval really exists','是否确实存在库存分配授权'),
('whether there is permission to reserve these units','是否有预留这些货品的权限'),
('the confirmed reservation decision','已经确认的预留授权结论'),
('whether the inquiry establishes a granted hold','该询问能否证明预留获准'),
('if a reservation permission was explicitly issued','是否明确授予了预留权限'),
('whether the units have a separately approved reservation','这些货品是否有单独批准的预留'),
('the evidence that a hold was or was not granted','预留是否获准的结论'),
('whether a reservation is authorized rather than merely possible','预留是否获准而非仅仅可能')
],
[
('whether a verified stock record exists','是否存在已核实库存记录'),
('if the stock observation is supported by an actual record','库存观察是否有实际记录支持'),
('the availability of verified inventory evidence','已核实库存证据是否存在'),
('whether the stock entry is absent or actually observed','库存条目是缺失还是已有实际观察'),
('if an inventory quantity has a confirmed source entry','库存数量是否有确认的来源记录'),
('the verified status of the stock evidence','库存证据的核实状态'),
('whether an observed zero is recorded rather than an absent entry','零库存是否确有记录而非条目缺失'),
('if the inventory observation is substantiated','库存观察是否获得证据佐证'),
('whether the stock figure comes from a validated record','库存数字是否来自已验证记录'),
('the existence of a confirmed inventory observation','是否存在已确认的库存观察'),
('if the current stock evidence is missing','当前库存证据是否缺失'),
('whether the number has documented stock support','该数量是否有库存记录依据')
],
[
('the documented applicable permission policy','有记录依据的适用权限政策'),
('which access rule is supported by the record','记录支持哪项访问规则'),
('the evidence of the governing permission rule','适用权限规则的证据'),
('the recorded access-control policy for the lookup','此次查询记录的访问控制政策'),
('which permission regime has documentary support','哪种权限制度有文档支持'),
('the applicable rule evidence','适用规则依据'),
('the policy basis for this inventory inquiry','此次库存询问的政策依据'),
('the permission standard evidenced by the record','记录所证明的权限标准'),
('the recorded authority policy rather than guessed rules','有记录的权限政策而非猜测规则'),
('the documented rule that governs the inquiry','规范本次询问的已记录规则'),
('the policy evidence associated with the request','与本次需求相关联的政策证据'),
('the rule supported by the verified permission record','已核实权限记录支持的规则')
]]
CONTEXT=[
('For the shift handover','为了交接班'),('For the warehouse note','为了仓库备注'),('For the customer-service update','为了客服更新'),('For the dispatch planning sheet','为了发货计划表'),('For the branch coordination memo','为了分店协调备忘'),('For the procurement discussion','为了采购讨论'),('For the supervisor briefing','为了主管简报'),('For the end-of-day summary','为了日终摘要'),('For the logistics meeting','为了物流会议'),('For the internal report','为了内部报告'),('For the inventory review','为了库存复核'),('For the operations checklist','为了运营清单'),('For the support ticket','为了支持工单'),('For the planning record','为了计划记录'),('For the stock inquiry follow-up','为了库存查询的后续处理'),('For the receiving-team note','为了收货组备注')]
FRAMES=[
('I only need: {x}.','我只需要：{x}。'),('please report {x}.','请报告{x}。'),('the requested information is {x}.','所需信息是{x}。'),('could you clarify {x}?','能否说明{x}？'),('include precisely {x}.','请准确包含{x}。'),('the fields to check are {x}.','要核对的信息是{x}。'),('tell me {x}, nothing else.','请告诉我{x}，其他信息不需要。'),('my question concerns {x}.','我问的是{x}。')]
ASK=[
('the relevant inventory issue; I have not specified what to check','相关库存问题，但还没有指定核对什么'),
('that item of information we discussed, without naming the field','之前讨论的那个信息，但没有说是哪一项'),
('the appropriate result, although the goal has not been defined','合适的结果，但目标还没有定义'),
('the right figure, without identifying which quantity','正确数字，但没有说明是哪种数量'),
('the status I need, though I have not stated the criterion','所需状态，不过没有说判断标准'),
('the report we mentioned, without saying what it should contain','提过的报告，但没有说明需要包含什么'),
('the inventory matter from earlier, without its details','之前的库存事项，但没有给出细节'),
('whatever is relevant; the requested field is unspecified','相关信息即可，但没有指定所需字段'),
('the usual answer, but there is no defined usual request here','平时的答案，但这里没有明确通常问什么'),
('the result of this check, without a defined check','这次核查的结果，但未定义核查内容'),
('the thing in the notes, without providing the notes or a question','备注里的事情，但没有给备注或具体问题'),
('whether things look right, without an acceptance criterion','事情是否合适，但没有验收标准'),
('the information for the form, although the form field is unknown','表单所需信息，但不知道具体栏位'),
('the answer to our earlier query, which is not included','之前查询的答案，但没有附上查询内容'),
('what should be done about the stock, with no concrete request','库存应该怎么处理，但没有具体要求'),
('the missing detail, without specifying which detail is missing','缺失的细节，但没说明缺的是哪项')]
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
    out=pathlib.Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=False)
    rng=random.Random(20261212);seen=set();rows=[];g=0
    counts={0:1200,1:720,2:320,3:180,4:100,5:80,6:80}
    for mask in range(64):
        idx=[i for i in range(6) if mask&(1<<i)]
        n=counts[len(idx)];made=0;tries=0
        while made<n:
            tries+=1
            if tries>n*300:raise RuntimeError('DIVERSITY_EXHAUSTED')
            ctx=rng.choice(CONTEXT);fr=rng.choice(FRAMES);order=idx[:];rng.shuffle(order)
            clauses=[rng.choice(CLAUSES[i]) for i in order] if idx else [rng.choice(ASK)]
            q=[ctx[0]+', '+fr[0].format(x='; and '.join(c[0] for c in clauses)),ctx[1]+'，'+fr[1].format(x='；以及'.join(c[1] for c in clauses))]
            keys=[norm(s) for s in q]
            if len(set(keys))!=2 or any(k in seen for k in keys):continue
            seen.update(keys);g+=1;made+=1
            for l,s in zip(('en','zh'),q):
                rows.append({'id':f'overnight-{g:06d}-{l}','family':f'overnight-{g:06d}','lang':l,'question':s,'target':{'ask':not idx,'focus':[F[i] for i in idx]}})
    # No previous train/dev data is consumed. Label mapping is authored, not external truth.
    rng.shuffle(rows)
    raw=''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in rows).encode()
    (out/'train.jsonl').write_bytes(raw)
    meta={'status':'AUTHOR_SYNTHETIC_TRAIN_ONLY','schema':'dh-r56-compositional-intent-train/v1','rows':len(rows),'groups':g,'unique_normalized_questions':len(seen),'sha256':sha(raw),'seed':20261212,'rights':'Original authored synthetic examples, no external source','limitations':'Compositional shared phrase/context templates, not statistically independent examples; no dev/test/reference accessed; no qualification'}
    (out/'manifest.json').write_text(json.dumps(meta,indent=2)+'\n')
    print(json.dumps(meta),flush=True)
if __name__=='__main__':main()
