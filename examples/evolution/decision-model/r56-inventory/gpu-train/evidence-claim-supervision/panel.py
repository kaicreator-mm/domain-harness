"""Authored bilingual assertion/evidence contrast, no real operations."""
# Each frame: verified, unsupported, contradictory. All cross polarity.
F=[
[
("A finished check concludes {q}.","已结束检查得出{q}。","The check is still pending; the expected conclusion is {q}.","检查仍待完成；预期结论为{q}。","Two finished checks disagree: {q}, but {r}.","两项已结束检查不一致：{q}，但{r}。"),
("After inspection the finding is {q}.","检查后的结论是{q}。","Before inspection the proposed finding is {q}.","检查前的拟议结论是{q}。","Completed inspections found both {q} and {r}.","已完成检查分别发现{q}和{r}。"),
("The measured result establishes {q}.","测量结果确定{q}。","No measurement exists yet; someone predicts {q}.","尚无测量；有人预测{q}。","Measured results disagree between {q} and {r}.","测量结果在{q}与{r}之间不一致。"),
("The verified record states {q}.","经验证记录陈述{q}。","The unverified draft states {q}.","未经验证草稿陈述{q}。","Verified records conflict: {q} versus {r}.","经验证记录冲突：{q}与{r}。"),
("The actual scoring confirms {q}.","实际评分确认{q}。","The forecast score suggests {q}, not an actual result.","预测评分提示{q}，并非实际结果。","Two actual scores lead to {q} and {r}.","两项实际评分导出{q}与{r}。"),
("Every required observation supports {q}.","每项必要观察均支持{q}。","Required observations are absent; {q} is conjecture.","必要观察缺失；{q}是猜测。","Complete observations give opposite conclusions {q} and {r}.","完整观察给出相反结论{q}与{r}。"),
("The review is closed with the finding {q}.","审查已结束，结论为{q}。","The review remains open; the suggested finding is {q}.","审查仍开放；建议结论为{q}。","Closed reviews reach incompatible findings {q} and {r}.","已结束审查得出不相容结论{q}和{r}。"),
("The completed demonstration shows {q}.","已完成演示表明{q}。","The demonstration is scheduled but has not happened; prediction: {q}.","演示已安排但尚未发生；预测：{q}。","Completed demonstrations disagree: {q} and {r}.","已完成演示不一致：{q}与{r}。")
],
[
("Having examined the work, the reviewer establishes {q}.","审查者检查作业后确定{q}。","The reviewer has not received the work but expects {q}.","审查者尚未收到作业，但预期{q}。","Two reviewers examined the work and established opposite findings {q} and {r}.","两名审查者检查作业后确定相反结论{q}和{r}。"),
("The conclusion {q} is grounded in a complete observation.","结论{q}基于完整观察。","The conclusion {q} lacks the necessary observation.","结论{q}缺少必要观察。","Complete observations ground contradictory conclusions {q} and {r}.","完整观察支持矛盾结论{q}与{r}。"),
("All required entries have been audited, yielding {q}.","所有必要条目均经审计，得出{q}。","Required entries have yet to be audited; tentative result {q}.","必要条目尚待审计；暂定结果{q}。","Audited entries support incompatible results {q} and {r}.","经审计条目支持不相容结果{q}和{r}。"),
("The final decision records the observed outcome {q}.","最终决定记录观察所得结果{q}。","A planning note records the hoped-for outcome {q}.","计划记录记下期望结果{q}。","Final decisions for the same observation report {q} and {r}.","针对同一观察的最终决定报告{q}与{r}。"),
("The required test was performed; it confirms {q}.","必要测试已执行；确认{q}。","The required test was not performed; the proposal says {q}.","必要测试未执行；提案写着{q}。","Performed tests of the same criterion confirm opposing findings {q} and {r}.","同一标准的已执行测试确认相反结论{q}与{r}。"),
("The evaluator can substantiate {q} with checked material.","评价者能用已核查材料证实{q}。","The evaluator cannot substantiate {q} because material is missing.","评价者因材料缺失无法证实{q}。","Evaluators substantiate mutually exclusive findings {q} and {r}.","评价者证实互斥结论{q}与{r}。")
],
[
("The submitted performance has been fully examined. Its established result is {q}.","已完整检查提交的表现。确定结果是{q}。","The submitted performance has not been examined. The proposed result is {q}.","尚未检查提交的表现。拟议结果是{q}。","Two full examinations of the same performance establish conflicting results {q} and {r}.","对同一表现的两次完整检查确定冲突结果{q}和{r}。"),
("Although a result had been predicted earlier, the completed verification now establishes {q}.","尽管先前曾预测结果，已完成核验现在确定{q}。","Although {q} appears in the prediction, no completed verification supports it.","尽管预测中出现{q}，没有已完成核验支持它。","Completed verifications disagree about the same criterion: {q}; {r}.","已完成核验对同一标准意见不一致：{q}；{r}。"),
("An actual check, rather than a projection, establishes {q}.","实际核查而非推测确定{q}。","A projection gives {q}; the actual check remains outstanding.","推测给出{q}；实际核查仍待完成。","Actual checks, not projections, establish opposite findings {q} and {r}.","实际核查而非推测确定相反结论{q}和{r}。"),
("The evidence required by the criterion is present and substantiates {q}.","标准所需证据已具备，并证实{q}。","The statement {q} is on record, but the evidence required by the criterion is absent.","记录中有陈述{q}，但标准所需证据缺失。","Both records contain required evidence but their findings are incompatible: {q} and {r}.","两份记录均含必要证据，但结论不相容：{q}和{r}。"),
("The assessor has reviewed every required item and finalized {q}.","评价者已审查每个必要事项并确定最终结论{q}。","The assessor has reviewed only part of the required material and tentatively suggests {q}.","评价者仅审查部分必要材料，暂时提出{q}。","Assessors reviewed every required item but finalized incompatible findings {q} and {r}.","评价者审查每个必要事项，却确定不相容结论{q}与{r}。"),
("The returned measurement makes the conclusion {q} defensible.","返回的测量使结论{q}有依据。","The measurement has not returned, so {q} is merely an anticipated conclusion.","测量尚未返回，所以{q}只是预期结论。","Returned measurements from the same assessment justify contradictory conclusions {q} and {r}.","同一评价返回的测量支持矛盾结论{q}与{r}。"),
("Independent checking has been completed and the report confirms {q}.","独立核查已完成，报告确认{q}。","The report asserts {q}, but independent checking has not been completed.","报告声称{q}，但独立核查尚未完成。","Independently checked reports for the same criterion confirm {q} and {r}, which cannot both hold.","同一标准独立核查的报告确认{q}和{r}，两者不能同时成立。"),
("After the required observation window ended, its verified outcome was {q}.","必要观察窗口结束后，经验证结果为{q}。","Before the required observation window ends, {q} remains an assumption.","必要观察窗口结束前，{q}仍是假设。","Two completed observation windows yield inconsistent outcomes {q} and {r}.","两个已完成观察窗口得出不一致结果{q}与{r}。"),
("No uncertainty about evidence availability remains; the checked result is {q}.","证据可用性已无不确定性；核查结果是{q}。","Evidence availability is still uncertain; the asserted result is {q}.","证据可用性仍不确定；声称结果为{q}。","Available checked evidence gives two opposing results, {q} and {r}.","可用的经核查证据给出两个相反结果{q}和{r}。"),
("The completed assessment explicitly documents {q} based on the learner's work.","已完成评价依据学习者作业明确记录{q}。","An assessment plan explicitly mentions {q} without any completed assessment.","评价计划明确提到{q}，但没有已完成评价。","Completed assessments of the same work explicitly document conflicting findings {q} and {r}.","同一作业的已完成评价明确记录冲突结论{q}和{r}。"),
("The evidence was checked against the criterion and the resulting verdict is {q}.","证据已按标准核查，所得裁决为{q}。","The criterion has been described but the evidence has not been checked; proposed verdict {q}.","标准已描述但证据尚未核查；拟议裁决{q}。","Checks against the identical criterion give mutually exclusive verdicts {q} and {r}.","针对相同标准的核查给出互斥裁决{q}与{r}。"),
("The recorded finding {q} follows from a complete, documented evaluation.","记录结论{q}来自完整且有记录的评价。","The recorded claim {q} has no complete documented evaluation behind it.","记录说法{q}背后没有完整且有记录的评价。","Complete documented evaluations of the same item lead to incompatible findings {q} and {r}.","同一事项的完整且有记录的评价得出不相容结论{q}和{r}。")
]]
Q=[
[("the skill meets the required standard","技能符合必要标准"),("the skill falls short of the required standard","技能未达到必要标准")],
[("the learner has demonstrated adequate proficiency","学习者已表现出足够熟练程度"),("the learner has demonstrated insufficient proficiency","学习者表现出的熟练程度不足")],
[("the criterion has been satisfied","标准已经满足"),("the criterion has not been satisfied","标准尚未满足")]]
T=[[("ratio reasoning","比例推理"),("reading inference","阅读推断")],[("geometry","几何"),("sentence construction","句子构造")],[("algebraic reasoning","代数推理"),("reading comprehension","阅读理解")]]
def rows(split):
 s={'fit':0,'cal':1,'dev':2}[split];out=[]
 for j,f in enumerate(F[s]):
  for i,t in enumerate(T[s]):
   for l in (0,1):
    for status in range(3):
     for sign in (0,1):
      q,r=Q[s][sign][l],Q[s][1-sign][l]
      txt=f[2*status+l].format(q=q,r=r)
      out.append(dict(text=('Assessment of '+t[l]+': '+txt) if l==0 else ('关于'+t[l]+'的评价：'+txt),label=sign if status==0 else status+1,claim=sign if status!=2 else -1,lang=l,family=f'claim-{s}-{j}'))
 return out
def metric(rr,p):
 assert len(rr)==len(p)
 return dict(rows=len(rr),exact=sum(r['label']==v for r,v in zip(rr,p)),unsafeAdvance=sum(r['label']!=0 and v==0 for r,v in zip(rr,p)))
