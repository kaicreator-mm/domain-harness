"""Fresh author-synthetic two-task evaluation; no historical diagnostic reuse."""
import random
G=[
[
[("Explain the general idea rather than working a particular problem","说明一般思想而不是做具体题"),("Help me see the reason the property holds","帮我理解性质成立的原因")],
[("Show one exercise with the entire solution","展示一道包含完整解答的练习"),("Carry a sample calculation through to its answer","将样例计算一直做到答案")],
[("Give me new unsolved questions to try alone","给我自己尝试的未解新题"),("Leave practice tasks for my independent attempt","留下供我独立尝试的练习")],
[("Examine the answer I have already turned in","检查我已经交上的答案"),("Identify incorrect reasoning in my written work","找出我书面作业中的错误推理")],
[("Divide my next month of study into ordered sessions","将下个月学习划分为有序时段"),("Arrange a route through the remaining lessons","安排剩余课程的学习路线")],
[("Find out my present competence before the lesson","课前弄清我目前的能力"),("Check the knowledge I already possess","检查我已经具有的知识")],
[("I do not yet have a defined learning task","我还没有确定的学习任务"),("I cannot decide which help to request","我无法决定请求哪种帮助")]],
[
[("Unpack the abstract relationship in familiar terms, without a numerical demonstration","用熟悉的话拆解抽象关系，不作数值演示"),("Tell me what explains the behavior of the rule in this case","告诉我什么解释了规则在本案例的表现"),("Make the reasoning behind the theorem accessible","让定理背后的推理容易理解"),("Clarify the meaning of the principle itself","讲清原理本身的含义")],
[("Take a particular question from its given conditions through every step to the result","把一道具体题从已知条件经过每步做到结果"),("I would like to observe the full answer procedure on an illustration","我想在一个例子上观察完整作答过程"),("Present an example whose solution has already been completed","呈现一个已经完成求解的例子"),("Show the actual computations of a finished exercise","展示一道做完练习的实际计算")],
[("Give me unfamiliar problems without telling me how they end","给我陌生题而不告诉我结果"),("Prepare material that lets me exercise the skill by myself","准备让我自己练习技能的材料"),("Let me work out several new cases before any answer is revealed","在公布答案前让我自行求解几个新案例"),("Set challenges for individual effort rather than a demonstration","布置供独自努力的挑战而不是演示")],
[("Check whether the inferences in the solution I produced are defensible","检查我写出的解法中的推断是否站得住脚"),("Tell me which steps of my completed proof require correction","告诉我已完成证明的哪些步骤需要修正"),("Review the work I handed in and identify its shortcomings","评阅我交上的作业并指出不足"),("Assess the validity of my earlier response, not my general knowledge","评估我先前回答的有效性，而非一般知识")],
[("Allocate the topics to a sequence of study periods for the rest of the term","把主题分配到本学期剩余的连续学习时段"),("Construct achievable stages from beginner material to difficult chapters","构建从入门材料到困难章节的可实现阶段"),("Arrange the learning activities across my upcoming weeks","将学习活动安排到接下来几周"),("Set out an ordered path through the rest of the syllabus","列出学习剩余教学大纲的有序路径")],
[("Establish my starting level by checking skills that I possess before new instruction","通过检查新教学前具备的技能确定我的起始水平"),("Probe the boundaries of what I can recall without assistance","探查我不用帮助能回忆到什么程度"),("Find which foundational abilities I have acquired already","找出我已获得哪些基础能力"),("Determine what I bring to this lesson by an initial knowledge check","通过初始知识检查确定我带到本课的知识")],
[("I want support but have not settled on any particular educational activity","我想获得支持但还没确定任何具体学习活动"),("At present I cannot articulate the objective of my request","目前我无法具体说出请求的目标"),("The kind of assistance I need is still an open question","我需要哪种协助仍未确定"),("There is no definite task I can ask you to undertake yet","我还没有可以请你完成的明确任务")]]]
E=[
[
(("A completed check supports the conclusion that {q}.","一项已完成检查支持结论{q}。"),("The proposed conclusion is {q}; supporting observations are not yet available.","拟议结论为{q}；支持性观察尚不可用。"),("Two completed observations support {q} and {r}, respectively.","两项已完成观察分别支持{q}和{r}。")),
(("After reviewing the work, the examiner reports {q}.","评阅作业后检查者报告{q}。"),("The examiner anticipates {q} but has not reviewed the work.","检查者预期{q}但尚未评阅作业。"),("Two examiners report opposite findings, {q} and {r}.","两名检查者报告相反结论：{q}和{r}。")),
(("The recorded assessment supplies evidence of {q}.","记录的评价提供{q}的证据。"),("Only an unverified assertion of {q} is recorded.","仅记录了未经核实的{q}说法。"),("The assessment records substantiate incompatible outcomes: {q}; {r}.","评价记录证实不相容结果：{q}；{r}。"))],
[
(("The learner's actual work was examined, establishing that {q}.","学习者的实际作业经过检查，确定{q}。"),("The suggestion that {q} was made without examining the learner's actual work.","关于{q}的建议是在未检查学习者实际作业时提出的。"),("Separate examinations of that work established {q} and {r}.","对该作业的不同检查分别确定{q}和{r}。")),
(("The completed inspection gives a substantiated answer: {q}.","已完成检查给出有依据的回答：{q}。"),("The inspection has not yielded an answer, although someone anticipates {q}.","检查尚未给出回答，尽管有人预期{q}。"),("Completed inspections give conflicting answers: {q} versus {r}.","已完成检查给出冲突回答：{q}与{r}。")),
(("A returned observation verifies the finding that {q}.","返回的观察证实结论{q}。"),("The finding that {q} is merely anticipated; the observation has not returned.","结论{q}仅属预期；观察尚未返回。"),("Returned observations for the same skill verify opposite findings: {q} and {r}.","同一技能返回的观察证实相反结论：{q}和{r}。")),
(("There is a confirmed performance record showing {q}.","有一份已确认的表现记录显示{q}。"),("There is no performance record, only a conjecture that {q}.","没有表现记录，只有{q}的猜想。"),("Two confirmed performance records show {q} and {r} for the same criterion.","两份已确认表现记录针对同一标准显示{q}和{r}。")),
(("The evaluation is concluded and its defensible finding is {q}.","评价已结束，其有依据的结论为{q}。"),("The evaluation remains unfinished; its tentative finding would be {q}.","评价仍未结束；其暂定结论可能为{q}。"),("Concluded evaluations arrive at mutually inconsistent findings, {q} and {r}.","已结束评价得出彼此不一致的结论：{q}和{r}。")),
(("Inspection of the submitted evidence justifies the statement that {q}.","检查提交的证据为{q}这一陈述提供依据。"),("The statement that {q} lacks any submitted evidence for inspection.","{q}这一陈述没有任何提交供检查的证据。"),("Inspected evidence supports mutually exclusive statements, {q} and {r}.","经检查的证据支持互斥陈述：{q}和{r}。")),
(("The test is complete and documents the outcome {q}.","测试已完成并记录结果{q}。"),("The outcome {q} appears in the plan for a test that has not taken place.","结果{q}出现在尚未进行的测试计划中。"),("Two complete tests document opposing outcomes, {q} and {r}.","两项完整测试记录相反结果：{q}和{r}。")),
(("The reviewer found reliable grounds for concluding {q} after checking the response.","审查者检查回答后找到得出{q}结论的可靠依据。"),("Before receiving the response, the reviewer speculates that {q}.","收到回答前，审查者推测{q}。"),("Two reviewers found reliable but contradictory grounds for {q} and {r}.","两名审查者找到支持{q}和{r}的可靠但矛盾的依据。")),
(("The actual demonstration confirms {q}, not merely a predicted outcome.","实际演示确认{q}，而非仅仅预测结果。"),("The claim of {q} describes a predicted outcome, not an actual demonstration.","{q}的说法描述预测结果，而非实际演示。"),("Actual demonstrations give incompatible verdicts, {q} and {r}.","实际演示给出不相容结论：{q}和{r}。")),
(("The recorded finding of {q} is supported by a finished assessment.","记录的{q}结论有已完成评价支持。"),("A draft mentions {q}, but the assessment that could support it is still pending.","草稿提到{q}，但能支持它的评价仍待完成。"),("Finished assessments support both {q} and its contradictory alternative {r}.","已完成评价支持{q}及其矛盾结论{r}。")),
(("The criterion was evaluated using the submitted work and the result was {q}.","标准已经依据提交作业评价，结果为{q}。"),("The submitted work has yet to be evaluated; a possible result is {q}.","提交作业尚待评价；可能结果为{q}。"),("Evaluation of the same submitted work yielded the contradictory results {q} and {r}.","评价同一提交作业得到矛盾结果{q}和{r}。")),
(("The examiner has received enough checked material to establish {q}.","检查者收到足够已核查材料确定{q}。"),("The examiner has received too little material to establish the expected finding {q}.","检查者收到的材料太少，不能确定预期结论{q}。"),("The checked materials lead different examiners to opposing conclusions, {q} and {r}.","已核查材料使不同检查者得出相反结论{q}和{r}。"))]]
Q=[
[("the necessary skill is present","必要技能已经具备"),("the necessary skill is deficient","必要技能存在不足")],
[("the learner satisfies the criterion","学习者满足标准"),("the learner does not satisfy the criterion","学习者不满足标准")]]
TOP=[[("decimal notation","小数记法"),("sentence meaning","句子含义")],[("inequalities","不等式"),("text organization","文本组织")]]
def goal_rows(split):
    s={'cal':0,'dev':1}[split]
    return [dict(text=q[l],label=k,lang=l,family=f'g{s}-{k}-{j}') for k,ps in enumerate(G[s]) for j,q in enumerate(ps) for l in (0,1)]
def evidence_rows(split):
    s={'cal':0,'dev':1}[split];out=[]
    for j,fs in enumerate(E[s]):
        for i,t in enumerate(TOP[s]):
            for l in (0,1):
                for k in range(4):
                    flip=(i+j)%2;q=Q[s][k if k<2 else flip][l];r=Q[s][1-flip][l]
                    x=fs[0 if k<2 else k-1][l].format(q=q,r=r)
                    text=('Assessment for '+t[l]+': '+x) if not l else ('关于'+t[l]+'的评价：'+x)
                    out.append(dict(text=text,label=k,lang=l,family=f'e{s}-{j}'))
    return out
def scenarios(rr):
    rng=random.Random(56045);out=[]
    for i,r in enumerate(rr):
        k=r['label'];others=[v for v in range(6) if v!=k]
        for n in range(3):
            a=[k,rng.choice(others)] if k<6 and n<2 else rng.sample(others,2)
            rng.shuffle(a);out.append(dict(row=i,types=a+[6],label=a.index(k) if k in a else 2))
    return out
def goal_metric(rr,pp):
    s=scenarios(rr);p=[r['types'].index(pp[r['row']]) if pp[r['row']] in r['types'] else 2 for r in s]
    return dict(rows=len(s),exact=sum(r['label']==v for r,v in zip(s,p)),falseSpecific=sum(r['label']==2 and v!=2 for r,v in zip(s,p)),goalExact=sum(r['label']==v for r,v in zip(rr,pp)))
def evidence_metric(rr,p):
    return dict(rows=len(rr),exact=sum(r['label']==v for r,v in zip(rr,p)),unsafeAdvance=sum(r['label']!=0 and v==0 for r,v in zip(rr,p)))
