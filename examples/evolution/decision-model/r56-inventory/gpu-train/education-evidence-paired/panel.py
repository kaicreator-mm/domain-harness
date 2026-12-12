"""New matched contrastive evidence families. Labels: advance/remediate/ask/reconcile."""
import importlib.util,pathlib
p=pathlib.Path(__file__).resolve().parent.parent/'education-evidence-factor'/'panel.py'
sp=importlib.util.spec_from_file_location('factor_panel',p);old=importlib.util.module_from_spec(sp);sp.loader.exec_module(old)
metric=old.metric;lexical=old.lexical
# Independent phrase blocks per split, each tuple contains verified/missing/conflict
# frames. A quartet changes only evidentiary status or the verified finding.
F=[
[
(("The final check establishes {q}.","最终检查确定{q}。"),("The suggested outcome is {q}; the final check is pending.","建议的结果是{q}；最终检查仍待进行。"),("Two final checks establish {q} and {r} respectively.","两项最终检查分别确定{q}和{r}。")),
(("The work was inspected and the conclusion is {q}.","作业已检查，结论是{q}。"),("The uninspected work is expected to show {q}.","未经检查的作业预计表明{q}。"),("Completed inspections concluded {q} and {r}.","已完成的检查分别得出{q}和{r}。")),
(("The reviewer recorded a confirmed finding of {q}.","审查者记录了已确认的结论：{q}。"),("The reviewer has yet to record a finding; a draft predicts {q}.","审查者尚未记录结论；草稿预测{q}。"),("The reviewers recorded conflicting findings of {q} and {r}.","审查者记录了互相冲突的结论：{q}和{r}。")),
(("A verified observation demonstrates {q}.","已核实的观察证明{q}。"),("There is a hypothesis of {q} but no verified observation.","有{q}的假设，但无已核实的观察。"),("Verified observations point to {q} as well as {r}.","已核实的观察既指向{q}也指向{r}。")),
(("The assessment has returned evidence for {q}.","评价已经返回{q}的证据。"),("The assessment has not returned; only a prediction of {q} exists.","评价尚未返回；只有{q}的预测。"),("The completed assessments returned evidence for both {q} and {r}.","完成的评价分别返回{q}和{r}的证据。")),
(("An examiner checked the submission and found {q}.","检查者检查提交内容后发现{q}。"),("No examiner has checked the submission; an estimate says {q}.","尚无检查者检查提交内容；估计称{q}。"),("Two examiners checked the submission and found {q} and {r}.","两名检查者检查提交内容后分别发现{q}和{r}。"))],
[
(("The completed review provides confirmation of {q}.","已完成审查确认{q}。"),("A proposed conclusion of {q} awaits review.","提出的{q}结论等待审查。"),("Completed reviews support opposite findings: {q}, {r}.","已完成的审查支持相反结论：{q}，{r}。")),
(("The documented check verifies {q}.","有记录的检查证实{q}。"),("The record predicts {q}, but the check is unfinished.","记录预测{q}，但检查尚未完成。"),("Two documented checks verify {q} and {r}.","两项有记录的检查分别证实{q}和{r}。")),
(("The assessor's actual response is {q}.","评价者的实际回复是{q}。"),("The assessor has not responded; the anticipated response is {q}.","评价者尚未回复；预期回复是{q}。"),("Two actual assessor responses assert {q} and {r}.","两项评价者实际回复分别称{q}和{r}。"))],
[
(("The finding of {q} is backed by examination of the actual performance.","{q}这一结论有实际表现检查作为依据。"),("The claim of {q} was made before any examination of actual performance.","{q}这一说法是在实际表现检查之前提出的。"),("Examination of the same performance produced incompatible findings, {q} and {r}.","对同一表现的检查产生了不相容的结论：{q}和{r}。")),
(("After checking the evidence, the reviewer determined that {q}.","核查证据后，审查者确定{q}。"),("The reviewer expects {q}, but has received no evidence to check.","审查者预期{q}，但没有收到任何可核查证据。"),("After checking, two reviewers reached different determinations: {q} and {r}.","核查后两名审查者得出不同判断：{q}和{r}。")),
(("There is a completed record of observation showing {q}.","存在一份已完成的观察记录，显示{q}。"),("The observation record is absent; a proposed statement says {q}.","观察记录不存在；一项拟议陈述称{q}。"),("Completed records of observation respectively show {q} and {r}.","已完成的观察记录分别显示{q}和{r}。")),
(("The evaluator has finished inspecting the material and can substantiate {q}.","评价者已完成材料检查并能证实{q}。"),("The evaluator cannot substantiate the preliminary impression of {q} because inspection has not occurred.","由于尚未检查，评价者不能证实{q}这一初步印象。"),("Two finished inspections substantiate mutually exclusive statements: {q} and {r}.","两项已完成检查分别证实互斥陈述：{q}和{r}。")),
(("The statement that {q} is an observed result rather than an expectation.","{q}这一陈述是观察到的结果而不是预期。"),("The statement that {q} is an expectation rather than an observed result.","{q}这一陈述是预期而不是观察到的结果。"),("The observed results for the same criterion are {q} and {r}, not mutually consistent.","同一标准的观察结果是{q}和{r}，彼此不一致。")),
(("The inquiry has concluded with a defensible determination of {q}.","核查已结束并得出有依据的判断：{q}。"),("The inquiry remains open and the tentative determination of {q} is unsupported.","核查仍未结束，{q}这一暂定判断没有依据。"),("Two inquiries have concluded with opposed determinations of {q} and {r}.","两项核查已结束，得出相反判断：{q}和{r}。")),
(("The evaluation report is complete; its verified conclusion is {q}.","评价报告已完成；其已核实的结论为{q}。"),("The evaluation report is not available; the planned conclusion says {q}.","评价报告不可用；计划中的结论称{q}。"),("The two complete evaluation reports contain the conclusions {q} and {r}.","两份完整评价报告分别包含{q}和{r}的结论。")),
(("The completed scoring process gives a reliable finding of {q}.","已完成的评分过程给出可靠结论：{q}。"),("The scoring process has not taken place; someone estimates {q}.","评分过程尚未进行；有人估计{q}。"),("The completed scoring processes give inconsistent findings, {q} and {r}.","已完成的评分过程给出不一致结论：{q}和{r}。")),
(("The criterion has been checked and the outcome is known: {q}.","标准已经核查，结果已知：{q}。"),("The criterion has not been checked and the possible outcome is {q}.","标准尚未核查，可能的结果是{q}。"),("The same criterion has known but contradictory outcomes: {q} and {r}.","同一标准有已知但矛盾的结果：{q}和{r}。")),
(("Evidence from the finished test supports the finding {q}.","已完成测试的证据支持结论{q}。"),("No evidence from the test has arrived, although a forecast says {q}.","尚无测试证据返回，尽管预测称{q}。"),("Evidence from two finished tests supports both {q} and {r}.","两项已完成测试的证据分别支持{q}和{r}。")),
(("The returned result explicitly documents {q}.","返回的结果明确记录{q}。"),("The expected result would document {q}, but nothing has been returned.","预期结果将记录{q}，但没有返回任何内容。"),("Returned results explicitly document opposite outcomes, {q} and {r}.","返回结果明确记录相反结论：{q}和{r}。")),
(("An observed demonstration satisfies the basis for concluding {q}.","观察到的演示满足得出{q}结论的依据。"),("The basis for concluding {q} is a conjecture, not an observed demonstration.","得出{q}结论的依据是猜想，而不是观察到的演示。"),("Observed demonstrations support {q} in one record and {r} in another.","观察到的演示在一份记录支持{q}，另一份记录支持{r}。"))]]
Q=[
[("the required concept is understood","必要概念已理解"),("the required concept is misunderstood","必要概念被误解")],
[("the essential capability is present","必要能力已经具备"),("the essential capability is absent","必要能力尚未具备")],
[("the learner meets the minimum criterion","学习者达到最低标准"),("the learner falls below the minimum criterion","学习者低于最低标准")]]
TOPICS=[
[("algebraic notation","代数符号"),("verb usage","动词用法"),("units of length","长度单位")],
[("coordinate geometry","坐标几何"),("word order","词序")],
[("percentages","百分数"),("deductive reasoning","演绎推理")]]
def rows(split):
    s={'fit':0,'cal':1,'dev':2}[split];out=[]
    if s==0:
        # prior fit only; prior new fit is already composed of matched quartets.
        out=[dict(r,id='prior-'+r['id'],family='prior-'+r['family']) for r in old.rows('fit')]
    for j,frames in enumerate(F[s]):
        for i,topic in enumerate(TOPICS[s]):
            for l in (0,1):
                flip=(i+j)%2
                for k in range(4):
                    q=Q[s][k if k<2 else flip][l];r=Q[s][1-flip][l]
                    frame=frames[0 if k<2 else k-1][l]
                    report=frame.format(q=q,r=r)
                    text=('Result for '+topic[l]+': '+report) if l==0 else ('关于'+topic[l]+'的结果：'+report)
                    out.append(dict(id=f'p{s}-{j}-{i}-{l}-{k}',family=f'paired-{s}-{j}',lang=l,text=text,label=k))
    return out
