"""New author diagnostic phrases; distinct pools, no old evaluation data."""
P=[
[
("unpack the principle behind the method","拆解这个方法背后的原理"),
("make the underlying idea comprehensible","把背后的想法讲得容易理解"),
("say what the relation implies","说说这个关系意味着什么"),
("explain the mechanism producing the outcome","解释造成这个结果的机制")],
[
("take one numerical illustration through every step","把一个数值示例的每一步都做出来"),
("show a finished example from its premises to the result","展示从前提到结果的完整例子"),
("demonstrate the procedure on a completely answered exercise","用一道完全解答的练习演示流程"),
("give a concrete worked-out calculation","给出一次具体的完整计算")],
[
("supply fresh tasks for me to tackle independently","提供我能独立攻克的新任务"),
("set questions but keep their solutions to yourself","布置问题但先别公布解答"),
("let me try unfamiliar exercises unaided","让我不靠帮助尝试陌生练习"),
("prepare problems for solo practice","准备供自己练习的问题")],
[
("identify the flaws in the argument I submitted","指出我提交的论证里的缺陷"),
("critique the steps in my own finished response","评价我自己已完成回答的步骤"),
("tell me where my written attempt needs revision","告诉我写出的尝试哪里需要修改"),
("review the answer I produced and flag mistakes","评阅我写的答案并标记错误")],
[
("allocate upcoming lessons to the next six weeks","把即将学习的课程分配到后面六周"),
("chart a route through the subject matter","规划学完这门学科的路线"),
("arrange the chapters into successive study stages","把章节安排成连续的学习阶段"),
("organize a progression from fundamentals to advanced topics","安排从基础到进阶主题的学习进度")],
[
("ascertain what knowledge I possess before we begin","开始前查明我已经掌握的知识"),
("gauge my present grasp with a short assessment","用简短评价衡量我目前的掌握程度"),
("find the limits of what I remember already","找出我已经记得的内容范围"),
("determine which prerequisites I understand","确定我理解哪些先修知识")],
[
("I have not decided on a learning activity yet","我还没决定要开展什么学习活动"),
("the support I need is still unspecified","我需要什么支持还不明确"),
("I cannot articulate a particular task at present","我目前还无法说出具体任务"),
("I would like guidance but have not formed a request","我想得到指导但还没形成请求")]]
# split by phrase, not by bilingual row; 14 fit, 7 cal, 7 dev pairs.
# A second independently worded dev pool extends the diagnostic to 28 pairs.
D=[
[("clarify the intuition for this mathematical identity","讲清这个数学恒等式背后的直觉"),("describe why the conclusion is justified","说明这个结论为什么合理"),("make sense of the causal link in this phenomenon","讲明白这个现象的因果联系")],
[("walk all the way through a sample problem to its final value","把一道样题完整做到最终数值"),("present a solved illustration with no intermediate omissions","呈现不省略中间步骤的已解示例"),("use a fully completed case to illustrate the method","用一个完整做完的案例展示方法")],
[("leave new challenges for my own attempt without answers","留下不附答案的新挑战让我自己尝试"),("give unsolved tasks that require independent reasoning","给出需要独立推理的未解任务"),("provide questions for me to work on without hints","提供不带提示让我自己做的问题")],
[("point out weaknesses in the solution I handed over","指出我交出的解法有哪些不足"),("assess the correctness of my previous written response","评价我先前书面回答的正确性"),("find incorrect steps in the proof I attempted","找出我尝试证明中的错误步骤")],
[("divide the remaining syllabus among upcoming study blocks","把剩下的教学大纲分配到后续学习时段"),("map the path to mastering the subject over the term","规划本学期掌握这门学科的路线"),("put the learning activities in a workable time order","把学习活动安排成可行的时间顺序")],
[("check my level before introducing new material","介绍新材料前检查我的水平"),("discover which facts I can recall without assistance","发现我不用协助能回忆起哪些事实"),("probe the boundaries of my existing understanding","探查我已有理解的边界")],
[("I am unsure what kind of learning support to seek","我不确定应该寻求哪类学习支持"),("my objective has not taken shape","我的目标还没有成形"),("there is no specific question I can name yet","我还说不出具体的问题")]]
def rows(split):
    ix={'fit':[0,1],'cal':[2],'dev':[3]}[split]
    out=[(k,v) for k,p in enumerate(P) for j,v in enumerate(p) if j in ix]
    if split=='dev':out += [(k,v) for k,p in enumerate(D) for v in p]
    return [(k,s) for k,v in out for s in v]
