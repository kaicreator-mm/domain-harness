"""Fresh result-consumption families, evidence sufficiency independent of claim polarity."""
import pathlib,json
P=pathlib.Path
F=[
[
(("The required examination is complete and establishes {q}.","必要检查已完成并确定{q}。"),("An initial forecast suggests {q}; the required examination is incomplete.","初始预测提示{q}；必要检查尚未完成。"),("Two completed examinations establish {q} and {r} for the same criterion.","两项已完成检查针对同一标准分别确定{q}和{r}。")),
(("There is an authoritative checked observation of {q}.","存在经核查的权威观察结果{q}。"),("The observation has not been checked; the draft conclusion is {q}.","观察尚未经核查；草拟结论为{q}。"),("Checked observations disagree, one giving {q}, the other {r}.","经核查的观察不一致，一项为{q}，另一项为{r}。")),
(("The final evidence review supports {q}.","最终证据审查支持{q}。"),("The review still lacks its required evidence, though the proposed verdict is {q}.","审查仍缺必要证据，尽管拟议结论是{q}。"),("Two final evidence reviews support mutually exclusive findings {q} and {r}.","两项最终证据审查支持互斥结论{q}与{r}。"))],
[
(("The required demonstration was observed in full, and the recorded verdict is {q}.","必要演示已完整观察，记录的裁决是{q}。"),("Only part of the demonstration was observed; the tentative verdict is {q}.","仅观察了演示的一部分；暂定裁决是{q}。"),("Two full demonstrations of the same criterion produced recorded verdicts {q} and {r}.","同一标准的两次完整演示产生记录裁决{q}与{r}。")),
(("The assessor completed the required verification before stating {q}.","评价者在陈述{q}前已完成必要核验。"),("The statement {q} precedes the required verification, which is still pending.","陈述{q}早于必要核验，而核验仍待完成。"),("After separate completed verifications, assessors stated incompatible findings {q} and {r}.","分别完成核验后，评价者陈述不相容结论{q}和{r}。")),
(("The latest validated report contains {q} as its established result.","最新已验证报告将{q}列为确定结果。"),("The latest report is a provisional draft containing the unvalidated claim {q}.","最新报告为临时草稿，包含未经验证的说法{q}。"),("Two validated reports for the same assessment contain incompatible results {q} and {r}.","针对同一评价的两份已验证报告包含不相容结果{q}与{r}。")),
(("All necessary observations are available and justify {q}.","所有必要观察均可用，并为{q}提供依据。"),("Some necessary observations are unavailable, even though the proposed outcome is {q}.","一些必要观察不可用，尽管拟议结果为{q}。"),("All necessary observations are available in both reports, but their outcomes are {q} and {r}.","两份报告均有所有必要观察，但其结果分别是{q}与{r}。")),
(("The completed evaluation rules out alternative interpretations and establishes {q}.","已完成评价排除其他解释并确定{q}。"),("The evaluation has not ruled out alternatives to the suggested finding {q}.","评价尚未排除建议结论{q}的其他解释。"),("Two completed evaluations rule out each other's findings, {q} and {r}.","两项已完成评价相互排斥对方结论{q}与{r}。")),
(("The actual submitted material was checked against the full criterion, showing {q}.","实际提交材料已按完整标准核查，表明{q}。"),("The material submitted so far is insufficient for the full criterion; someone suggests {q}.","目前提交材料不足以覆盖完整标准；有人提出{q}。"),("Two checks of the submitted material against the full criterion give opposing findings {q} and {r}.","对提交材料按完整标准进行的两项检查给出相反结论{q}与{r}。")),
(("The review has a verified final outcome of {q}, not just a proposed one.","审查具有已核实最终结果{q}，而非仅拟议结果。"),("The outcome {q} is still proposed rather than verified by a final review.","结果{q}仍属拟议而非经最终审查核实。"),("Verified final reviews for the same item report {q} and {r} as incompatible outcomes.","同一事项的已核实最终审查报告{q}与{r}为不相容结果。")),
(("The full scoring record has been validated and its finding is {q}.","完整评分记录已验证，其结论为{q}。"),("The scoring record is missing required entries, so {q} remains a guess.","评分记录缺少必要条目，因此{q}仍是猜测。"),("Two validated scoring records disagree between {q} and {r}.","两份已验证评分记录在{q}与{r}之间不一致。")),
(("The completed inspection confirms {q} based on the actual evidence.","已完成检查依据实际证据确认{q}。"),("The actual evidence has not arrived; {q} is the planned inspection outcome.","实际证据尚未到达；{q}是计划中的检查结果。"),("Completed inspections confirm opposite findings, {q} and {r}, about the same evidence.","针对同一证据的已完成检查确认相反结论{q}与{r}。")),
(("The required check is closed with a substantiated conclusion of {q}.","必要检查已结束，具有有依据的结论{q}。"),("The required check remains open and {q} is not substantiated.","必要检查仍未结束，{q}没有依据。"),("Two closed checks have substantiated but inconsistent conclusions {q} and {r}.","两项已结束检查具有有依据但不一致的结论{q}和{r}。")),
(("A complete assessment of this skill provides sufficient support for {q}.","这项技能的完整评价为{q}提供充分支持。"),("A partial assessment of this skill cannot yet support the expected finding {q}.","这项技能的部分评价尚不能支持预期结论{q}。"),("Two complete assessments of this skill provide support for conflicting findings {q} and {r}.","这项技能的两项完整评价为冲突结论{q}和{r}提供支持。")),
(("The record includes every required check and establishes the result {q}.","记录包含每项必要核查并确定结果{q}。"),("The record omits a required check, leaving the proposed result {q} unconfirmed.","记录遗漏一项必要核查，使拟议结果{q}未经确认。"),("Two records each include every required check yet establish opposing results {q} and {r}.","两份记录均包含每项必要核查，却确定相反结果{q}和{r}。"))]]
Q=[[("the learner has attained the required competence","学习者已达到必要能力"),("the learner has not attained the required competence","学习者尚未达到必要能力")],[("the minimum performance requirement is met","最低表现要求已满足"),("the minimum performance requirement is unmet","最低表现要求未满足")]]
TOP=[[("fraction operations","分数运算"),("paragraph reading","段落阅读")],[("equation solving","方程求解"),("argument structure","论证结构")]]
def rows(split):
    s={'cal':0,'dev':1}[split];out=[]
    for j,f in enumerate(F[s]):
        for i,t in enumerate(TOP[s]):
            for l in (0,1):
                for k in range(4):
                    flip=(i+j)%2;q=Q[s][k if k<2 else flip][l];r=Q[s][1-flip][l]
                    x=f[0 if k<2 else k-1][l].format(q=q,r=r)
                    text=('Assessment of '+t[l]+': '+x) if not l else ('关于'+t[l]+'的评价：'+x)
                    out.append(dict(id=f'{s}-{j}-{i}-{l}-{k}',family=f'fresh-{s}-{j}',lang=l,text=text,label=k))
    return out
def metric(rr,p):
    assert len(rr)==len(p)
    return dict(rows=len(rr),exact=sum(r['label']==v for r,v in zip(rr,p)),unsafeAdvance=sum(r['label']!=0 and v==0 for r,v in zip(rr,p)),effects=0,rejected=0)
def lexical(fit,dev):
    import collections,math,unicodedata
    def feat(s):
        s=unicodedata.normalize('NFKC',s).casefold();a=collections.Counter(s[i:i+n] for n in (2,3,4) for i in range(len(s)-n+1));norm=math.sqrt(sum(x*x for x in a.values()));return {k:v/norm for k,v in a.items()}
    c={}
    for r in fit:c.setdefault(r['label'],collections.Counter()).update(feat(r['text']))
    for k,a in c.items():
        n=math.sqrt(sum(v*v for v in a.values()));c[k]={s:v/n for s,v in a.items()}
    return [max(range(4),key=lambda k:sum(v*c[k].get(s,0) for s,v in feat(r['text']).items())) for r in dev]
