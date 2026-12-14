"""Private synthetic assessment-result decision research; no previous cal/dev."""
import importlib.util,pathlib,collections,math,unicodedata
p=pathlib.Path(__file__).resolve().parent.parent/'education-result-consumption'/'panel.py'
spec=importlib.util.spec_from_file_location('prior',p);prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
# All three splits have separate evidence-source phrases and topics.
# One family is shared across four decisions and both languages.
# Missing evidence contains a tempting but unverified assessment claim.
F=[
[
("The completed assessment verifies {q}.","完成的评价证实{q}。"),
("The recorded observation establishes {q}.","已记录的观察确定{q}。"),
("The checked work demonstrates {q}.","经检查的作业表明{q}。"),
("The authorized assessor confirms {q}.","授权评价者确认{q}。")],
[
("A direct examination has established {q}.","直接检查已经确定{q}。"),
("The documented assessment conclusively shows {q}.","有记录的评价明确表明{q}。")],
[
("The examination is finished, and its finding is {q}.","检查已经结束，所得结论是{q}。"),
("The verified record leaves no doubt that {q}.","已核实的记录毫无疑问地表明{q}。"),
("The available completed observation supports the conclusion that {q}.","现有已完成的观察支持以下结论：{q}。"),
("The assessor has returned a substantiated finding: {q}.","评价者已返回有证据支持的结论：{q}。"),
("After inspecting the submitted work, the evaluator determined {q}.","检查提交的作业后，评价者确定{q}。"),
("The actual performance was checked against the criterion and showed {q}.","实际表现已按标准检查，显示{q}。")]]
M=[
[
("Someone guessed {q}, but the assessment has not returned any result.","有人猜测{q}，但评价尚未返回任何结果。"),
("The provisional claim is {q}; the work has not been checked.","暂时的说法是{q}；作业尚未检查。"),
("The learner expects {q}, but there is no observation yet.","学习者预期{q}，但还没有观察。"),
("An unchecked note suggests {q}; the required evidence is missing.","未经检查的记录称{q}；缺少必要证据。")],
[
("There is a tentative suggestion that {q}, without a completed examination.","有人暂时认为{q}，但没有完成检查。"),
("The expected finding is {q}; no documented assessment supports it yet.","预期结论是{q}；尚无有记录的评价支持。")],
[
("The only indication of {q} comes from a prediction made before inspecting the work.","关于{q}的唯一迹象来自检查作业前的预测。"),
("An anticipated outcome is {q}; the actual assessor's response is still outstanding.","预计结果是{q}；实际评价者的回复仍未取得。"),
("We have a statement claiming {q}, but nothing establishes that it was examined.","我们有一项声称{q}的陈述，但没有东西证明它经过检查。"),
("The record mentions {q} as a possibility and provides no usable basis for deciding.","记录将{q}列为一种可能性，没有提供可用的决策依据。"),
("The evaluation has not been completed, although a preliminary impression was {q}.","尽管初步印象是{q}，评价尚未完成。"),
("The report is only an expectation of {q}, not an observation of performance.","报告只是对{q}的预期，并非实际表现的观察。")]]
C=[
[
("One completed check found {q}; a second completed check found {r}.","一项已完成检查发现{q}；另一项已完成检查发现{r}。"),
("Two verified reports disagree: {q} versus {r}.","两份已核实报告不一致：{q}与{r}。"),
("The first assessor confirms {q} while the second confirms {r}.","第一位评价者确认{q}，第二位确认{r}。"),
("The two observations contradict one another: {q}; {r}.","两项观察相互矛盾：{q}；{r}。")],
[
("Completed evaluations give opposite conclusions: {q} and {r}.","已完成的评价给出相反结论：{q}与{r}。"),
("Two documented findings are incompatible: {q}, yet {r}.","两项有记录的结论不相容：{q}，却又{r}。")],
[
("The final summaries from two separate inspections state {q} and {r}, respectively.","两次独立检查的最终摘要分别称{q}和{r}。"),
("The same criterion has been assessed twice, yielding {q} in one report and {r} in the other.","同一标准已评价两次，一份报告得到{q}，另一份得到{r}。"),
("Both assessors have responded: one established {q}, the other established {r}.","两位评价者都已回复：一位确定{q}，另一位确定{r}。"),
("The detailed review says {q}, whereas the completed summary records {r}.","详细审查称{q}，而已完成的摘要记录{r}。"),
("Two substantiated records make mutually exclusive claims, namely {q} and {r}.","两份有证据支持的记录提出互斥的说法，即{q}和{r}。"),
("There are completed but opposing findings on the learner: {q}; alternatively {r}.","关于学习者存在已完成但相反的结论：{q}；另一个是{r}。")]]
Q=[
[
("the learner has mastered the required skill","学习者已经掌握必要技能"),
("the learner has not mastered the required skill","学习者尚未掌握必要技能")],
[
("the prerequisite competence has been demonstrated","已经展示先修能力"),
("the prerequisite competence has not been demonstrated","尚未展示先修能力")],
[
("the essential standard is satisfied","必要标准已经达到"),
("the essential standard remains unmet","必要标准仍未达到")]]
TOPICS=[
[("arithmetic","算术"),("word problems","应用题"),("grammar","语法"),("reading","阅读")],
[("statistics","统计"),("syntax","句法"),("measurement","测量"),("spelling","拼写")],
[("functions","函数"),("logic","逻辑"),("composition","作文"),("spatial reasoning","空间推理")]]
WRAP=[
("Assessment of {topic}. {report}","关于{topic}的评价。{report}"),
("Prior tool result concerning {topic}: {report}","关于{topic}的先前工具结果：{report}"),
("Decide the next learning step for {topic} using this observation: {report}","依据这一观察决定{topic}的下一学习步骤：{report}")]
def rows(split):
    s={'fit':0,'cal':1,'dev':2}[split];out=[]
    if s==0:
        out=[dict(r,family='old-'+r['family'],id='old-'+r['id']) for r in prior.rows('fit')]
    for j in range(len(F[s])):
        for i,t in enumerate(TOPICS[s]):
            for l in (0,1):
                for k in range(4):
                    flip=(i+j)%2
                    q=Q[s][k if k<2 else flip][l];r=Q[s][1-flip][l]
                    frame=(F[s] if k<2 else M[s] if k==2 else C[s])[j][l]
                    report=frame.format(q=q,r=r)
                    text=WRAP[s][l].format(topic=t[l],report=report)
                    out.append(dict(id=f'{s}-{j}-{i}-{l}-{k}',family=f'new-{s}-{j}',lang=l,text=text,label=k))
    return out
def metric(rr,pp):return prior.metric(rr,pp)
def feat(s):
    s='^'+unicodedata.normalize('NFKC',s).casefold()+'$';v=collections.Counter(s[i:i+n] for n in (2,3,4) for i in range(len(s)-n+1));n=math.sqrt(sum(x*x for x in v.values()));return {k:x/n for k,x in v.items()}
def lexical(fit,dev):
    c={}
    for r in fit:c.setdefault(r['label'],collections.Counter()).update(feat(r['text']))
    for k,v in c.items():
        n=math.sqrt(sum(x*x for x in v.values()));c[k]={s:x/n for s,x in v.items()}
    return [max(range(4),key=lambda k:sum(v*c[k].get(s,0) for s,v in feat(r['text']).items())) for r in dev]
