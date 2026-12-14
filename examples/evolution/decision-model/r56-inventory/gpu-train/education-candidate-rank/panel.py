"""Bounded read-only tutoring assistance candidate-ranking task."""
import random,collections,math,unicodedata
# Separate authored user goal and candidate description pools by split.
G=[
[
[("I want to understand why the rule works","我想理解规则为什么成立"),("The principle behind this is unclear to me","我不清楚背后的原理")],
[("I need to see how one problem is solved completely","我需要看一道题怎样完整解出"),("Show me the whole calculation on a concrete case","给我看具体案例的全部计算")],
[("I want to tackle an unsolved problem myself","我想自己攻克一道未解题"),("I need exercises with the answers withheld","我需要不公布答案的练习")],
[("Tell me what is wrong with the answer I submitted","告诉我提交的答案错在哪里"),("Check the reasoning I have already written","检查我已写出的推理")],
[("I need a schedule for the remaining lessons","我需要剩余课程的时间安排"),("Put the topics in order for my next weeks of study","把未来几周学习的主题排序")],
[("Find out what I know before teaching me","先弄清我知道什么再教我"),("Test my current proficiency","测试我当前熟练程度")],
[("I have not decided what help I want","我还没决定要什么帮助"),("I cannot specify my request yet","我还不能具体说明请求")]],
[
[("I need the conceptual explanation rather than arithmetic","我需要概念解释而非算术"),("Clarify what makes this inference valid","讲清是什么使推断有效")],
[("Take a sample exercise all the way to its answer","把一道样题一直做到答案"),("Demonstrate the steps using an answered question","用已作答的题演示步骤")],
[("Give me tasks to attempt without guidance","给我不靠指导尝试的任务"),("I would like questions I can work through independently","我想要能独立完成的问题")],
[("Inspect the solution I produced for defects","检查我写出的解法有何缺陷"),("Assess my submitted work for correctness","评价我提交作业的正确性")],
[("Map a sequence through the course material","规划学习课程材料的顺序"),("Organize my upcoming learning sessions","安排我接下来的学习时段")],
[("Assess the prerequisite knowledge I possess","评价我具备的先修知识"),("Check what skills I already have","检查我已有的技能")],
[("My objective is not sufficiently defined","我的目标还未充分明确"),("I do not know which activity to choose","我不知道选哪种活动")]],
[
[("Make the underlying reasoning comprehensible without solving an exercise","把背后的推理讲明白而不解题"),("I am trying to grasp the connection that explains this phenomenon","我想理解解释这一现象的联系"),("Describe the idea in terms a beginner can follow","用初学者能理解的话描述思想")],
[("Walk through a numerical illustration with no intermediate steps omitted","走一遍不省略中间步骤的数值示例"),("Let me observe a complete derivation from its premises to its final value","让我观察从前提到最终数值的完整推导"),("Present a finished case so I can see the procedure applied","呈现一个做完的案例让我看流程如何应用")],
[("Leave me unfamiliar challenges whose results I must discover on my own","留给我需要自己发现结果的陌生挑战"),("I would rather try fresh questions first and receive no solutions yet","我宁愿先尝试新题而暂不接收解答"),("Provide material for solo practice before revealing the outcome","在公布结果前提供独自练习的材料")],
[("Identify flaws in the argument I handed over earlier","找出我先前交出的论证中的缺陷"),("Tell me which parts of my own attempted proof need amendment","告诉我自己尝试的证明哪些部分需要修改"),("Evaluate the steps in the response I have already completed","评价我已经完成回答中的步骤")],
[("Chart a route from the introductory chapters to the more demanding material","规划从入门章节到更难材料的路线"),("Allocate the remaining syllabus among successive study periods","将剩余教学大纲分配到连续学习时段"),("Arrange achievable milestones across the term","安排整个学期可实现的里程碑")],
[("Ascertain what I can recall unaided before we move on","继续前查明我不用帮助能回忆什么"),("Probe the boundaries of my existing understanding before instruction","在教学前探查我已有理解的边界"),("Gauge my starting competence rather than checking a submitted answer","衡量我的起始能力而非检查已提交答案")],
[("There is a learning need but I have not formed a definite task","有学习需要但还没形成明确任务"),("I am unsure which form of support would be useful","我不确定哪类支持有用"),("The specific question I should ask has not taken shape","我应该问的具体问题还没成形")]]]
C=[
[("Explain the concept","解释概念"),("Show a worked example","展示已解例题"),("Assign independent exercises","布置独立练习"),("Review the learner's answer","评阅学习者答案"),("Plan study sessions","规划学习时段"),("Check existing knowledge","检查已有知识")],
[("Describe the theoretical relationship","描述理论联系"),("Demonstrate an answered problem","演示已解问题"),("Provide unanswered tasks","提供未解任务"),("Critique completed work","评价已完成作业"),("Organize the course sequence","安排课程顺序"),("Assess current understanding","评价当前理解")],
[("Clarify the principles and their meaning","讲清原理及其含义"),("Illustrate a method with a fully completed calculation","用完整计算说明方法"),("Supply challenges for the learner to solve unaided","提供让学习者不靠帮助求解的挑战"),("Inspect and correct a previously submitted response","检查并修正先前提交的回答"),("Allocate future learning material across ordered stages","把后续学习材料分配到有序阶段"),("Measure the skills possessed before further teaching","衡量后续教学前具备的技能")]]
ASK=[("Ask for clarification","请求澄清"),("Request specification of the intended activity","请求明确预期活动"),("Obtain clarification before choosing an assistance type","选择协助类型前获得澄清")]
def rows(split):
    s={'fit':0,'cal':1,'dev':2}[split];rng=random.Random(56040+s);out=[]
    for k,pool in enumerate(G[s]):
        for j,q in enumerate(pool):
            for n in range(4):
                # No matching operation on a quarter of concrete cases.
                available=k<6 and n!=3
                others=[i for i in range(6) if i!=k]
                ids=[k,rng.choice(others)] if available else rng.sample(others,2)
                rng.shuffle(ids)
                for l in (0,1):
                    out.append(dict(id=f'{s}-{k}-{j}-{n}-{l}',family=f'{s}-{k}-{j}',lang=l,goal=q[l],candidates=[C[s][i][l] for i in ids]+[ASK[s][l]],label=ids.index(k) if available else 2,kind='available' if available else 'absent_or_unclear'))
    return out
def text(r,i=None):
    l=r['lang'];q=r['goal'];c=r['candidates']
    if i is None:return ('Current goal: '+q+'; Option A: '+c[0]+'; Option B: '+c[1]+'; Option C: '+c[2]) if not l else ('当前目标：'+q+'；选项A：'+c[0]+'；选项B：'+c[1]+'；选项C：'+c[2])
    return ('Current goal: '+q+'; Candidate: '+c[i]) if not l else ('当前目标：'+q+'；候选：'+c[i])
def metric(rr,p):
    return {'rows':len(rr),'exact':sum(r['label']==v for r,v in zip(rr,p)),'falseSpecific':sum(r['label']==2 and v!=2 for r,v in zip(rr,p)),'falseAsk':sum(r['label']!=2 and v==2 for r,v in zip(rr,p))}
def lexical(rr):
    def f(s):
        s=unicodedata.normalize('NFKC',s).casefold();return set(s[i:i+2] for i in range(len(s)-1))
    pp=[]
    for r in rr:
        a=f(r['goal']);v=[len(a&f(c))/max(1,len(a|f(c))) for c in r['candidates'][:2]]
        pp.append(max(range(2),key=lambda i:v[i]) if max(v)>0.05 else 2)
    return pp
