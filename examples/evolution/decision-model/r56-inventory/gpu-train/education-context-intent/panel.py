"""New contextual information-intent task, prior atomic fit-only phrases."""
import pathlib,importlib.util
root=pathlib.Path(__file__).resolve().parent.parent
sp=importlib.util.spec_from_file_location('old_fit',root/'cross-domain-depth'/'panel.py');old=importlib.util.module_from_spec(sp);sp.loader.exec_module(old)
sp=importlib.util.spec_from_file_location('metric_impl',root/'workshop-context-intent'/'panel.py');mi=importlib.util.module_from_spec(sp);sp.loader.exec_module(mi)
metric=mi.metric;lexical=mi.lexical
C=[
[("Help me understand the relationship without doing the calculation.","帮我理解关系而不用进行计算。"),("Explain the idea that makes this result follow.","解释使结果成立的思想。")],
[("Demonstrate how to get the answer on one fully solved example.","用一个完整解出的例子演示如何得到答案。"),("Show me a concrete calculation from beginning to end.","给我从头到尾展示具体计算。")],
[("Give me some fresh exercises and let me solve them myself.","给我一些新练习让我自己求解。"),("Set unanswered questions for independent work.","布置供独立完成的未解题。")],
[("Examine the solution I wrote and tell me where I went wrong.","检查我写的解法并告诉我哪里错了。"),("Review my own completed answer for defects.","审查我自己已完成的答案有何缺陷。")],
[("Help me put the upcoming lessons in a sensible order.","帮我把后续课程按合理顺序安排。"),("Create a study sequence for the remaining topics.","为剩余主题安排学习顺序。")],
[("Check whether I already know the necessary prerequisites.","检查我是否已经知道必要先修知识。"),("Assess my starting level before we cover the next topic.","在学习下一个主题前评估我的起点。")],
[("I have not worked out what help to ask for.","我还没弄清要请求什么帮助。"),("My current learning request is not specific yet.","我当前的学习请求尚不具体。")]]
D=[
[("Make the mechanism behind the observed pattern intelligible.","把观察到的规律背后的机制讲明白。"),("Tell me why the argument works at the conceptual level.","告诉我论证为什么在概念层面成立。"),("Put the theoretical connection into words a novice can follow.","把理论联系换成初学者能理解的话。"),("Help me grasp what the mathematical statement actually means.","帮我理解数学陈述究竟意味着什么。")],
[("Take a particular problem all the way through to the numerical answer.","把一道具体题一直做到数值答案。"),("Use a finished case to illustrate the procedure with no missing steps.","用一个做完的案例演示不省略步骤的流程。"),("Present the entire derivation on a specific example.","在具体例子上呈现完整推导。"),("Walk me through an exercise that has been completely answered.","带我走完一道已经完整解答的练习。")],
[("Leave me novel tasks on which I can try the method without guidance.","留给我能不靠指导尝试方法的新任务。"),("Provide challenges for my own reasoning before revealing any results.","在公布结果前提供供我自己推理的挑战。"),("Let me attempt previously unseen questions with no solutions attached.","让我尝试之前没见过的不附解答的问题。"),("I need problems to work through independently, not completed examples.","我需要独立做的题，而不是做完的例子。")],
[("Identify the weaknesses in the reasoning I handed over.","找出我交出的推理中的薄弱之处。"),("Assess the correctness of the work I have already submitted.","评估我已经提交作业的正确性。"),("Tell me which parts of my attempted proof need amendment.","告诉我尝试的证明哪些部分需要修正。"),("Inspect the response I produced earlier and point out shortcomings.","检查我先前写出的回答并指出不足。")],
[("Map a progression through the subject over the coming weeks.","规划接下来几周学习这门学科的进度。"),("Allocate the remaining material among successive learning sessions.","将剩余材料分配到连续的学习时段。"),("Set out a route from the basics to the more demanding chapters.","列出从基础到较难章节的路线。"),("Organize my learning milestones into an achievable timetable.","把学习里程碑组织成可实现的时间表。")],
[("Ascertain how much of the foundation I retain before instruction.","在教学前查明我保留多少基础知识。"),("Probe my existing competence without introducing new material.","在不介绍新材料的情况下探查已有能力。"),("Determine what I can recall and do without assistance.","确定我无需帮助能回忆和完成什么。"),("Measure the knowledge I bring to the next stage of study.","衡量我进入下一学习阶段已有的知识。")],
[("I have an undefined learning need but cannot name the activity.","我有尚未定义的学习需要但说不出活动。"),("I still cannot articulate the particular support I seek.","我仍无法具体表达寻求的支持。"),("The objective for my present request has not taken shape.","我目前请求的目标还没成形。"),("I would like assistance, but the question itself remains unclear.","我想要帮助，但问题本身仍不明确。")]]
BG=[
[("The underlying rule was explained earlier.","之前已解释背后的规则。"),("A solved example has already been shown.","已经展示过已解例子。"),("The practice exercises were assigned yesterday.","昨天已经布置练习。"),("The learner's earlier answer was reviewed.","之前已评阅学习者的答案。"),("A study timetable has been established.","已经确定学习时间表。"),("The previous knowledge check is complete.","先前的知识检查已经完成。")],
[("The conceptual reasoning is already covered.","概念推理已讲过。"),("A complete calculation is in the previous report.","先前报告已有完整计算。"),("Independent tasks are already prepared.","独立任务已经准备好。"),("The submitted response has already received feedback.","提交的回答已收到反馈。"),("The next lessons already have a schedule.","后续课程已经有安排。"),("The initial proficiency assessment has finished.","初始熟练程度评价已经结束。")],
[("The earlier conversation clarified the theory.","先前交流已讲清理论。"),("A worked demonstration was completed in the previous session.","上次学习已经完成解题演示。"),("The learner already received material for solo practice.","学习者已收到独立练习材料。"),("Comments on the learner's submitted work are already available.","对学习者提交作业的点评已经可用。"),("The sequence of study stages was decided previously.","学习阶段顺序此前已经确定。"),("An earlier check established the starting knowledge level.","先前检查已经确定起始知识水平。")]]
F=[
[("Earlier result: {d} New request: {q}","先前结果：{d} 新请求：{q}"),("{q} Context from the last step: {d}","{q} 上一步的背景：{d}"),("The workflow has recorded {d} Now the learner asks: {q}","流程已经记录{d} 现在学习者问：{q}")],
[("We already completed the following: {d} What matters now is: {q}","我们已完成以下事项：{d} 现在重要的是：{q}"),("{q} This earlier report is background only: {d}","{q} 这个先前报告只是背景：{d}")],
[("The tutoring history states {d} Determine the learner's present request: {q}","辅导历史称{d} 确定学习者当前请求：{q}"),("{q} The previous activity should not be mistaken for the request: {d}","{q} 不应把之前的活动误认为请求：{d}"),("The completed part of the workflow was {d} The outstanding request is: {q}","流程已完成部分是{d} 尚待处理的请求是：{q}")]]
def rows(split):
    s={'fit':0,'cal':1,'dev':2}[split];pool=[[p for p in q[:3]] for q in old.E] if s==0 else C if s==1 else D
    out=[]
    for k,p in enumerate(pool):
        for j,q in enumerate(p):
            for i,f in enumerate(F[s]):
                d=(k+j+i+1)%6
                if d==k:d=(d+1)%6
                for l in (0,1):
                    out.append(dict(id=f'e{s}-{k}-{j}-{i}-{l}',family=f'e{s}-{k}-{j}',label=k,lang=l,text=f[l].format(d=BG[s][d][l],q=q[l]),distractor=d))
    return out
