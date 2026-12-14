"""Fresh author-synthetic joint role/intent research; no old diagnostic rows."""
import random,re
FIT=[
[("explain the relation between these ideas","解释这些概念之间的关系"),("clarify why this rule holds","讲清这条规则为什么成立")],
[("demonstrate the solution of one problem","演示一道题的解法"),("show an entire worked calculation","展示一项完整计算")],
[("assign questions for me to solve alone","布置让我自己求解的问题"),("prepare exercises without answers","准备不带答案的练习")],
[("critique my completed answer","评价我已完成的答案"),("identify errors in my written reasoning","指出我书面推理的错误")],
[("design a sequence of study sessions","设计学习时段的顺序"),("arrange the topics over several weeks","把主题安排到几个星期")],
[("test what I know at present","测试我目前知道什么"),("check my existing understanding","检查我已有的理解")],
[("help me choose what kind of assistance to request","帮我确定需要哪类协助"),("help me clarify what I want to ask","帮我明确想问什么")]]
CAL=[
[("describe why this mathematical statement is true","说明这个数学命题为什么正确"),("make the central notion easy to understand","把核心观念讲得容易理解")],
[("display each step of a completed example","展示一个已解示例的各个步骤"),("take a sample problem all the way to its result","把一道样题做到最后结果")],
[("leave fresh tasks for independent solving","留下供独立求解的新任务"),("provide drills while withholding the solutions","提供练习但不公布解答")],
[("point out the defects in the argument I submitted","指出我提交的论证中的缺陷"),("inspect my own solution for errors","检查我自己的解答是否有错误")],
[("schedule the remaining chapters in a sensible order","按合理顺序安排剩余章节"),("map a route through the material","规划学完材料的路线")],
[("find what prerequisites I have retained","找出我还记得哪些先修知识"),("probe how much I can do already","探查我现在已经能做多少")],
[("help me decide what sort of guidance I need","帮我决定需要哪种指导"),("help me work out what question I want to pose","帮我弄清想提出什么问题")]]
DEV=[
[("put the reason this conclusion follows into ordinary language","用日常语言说出这个结论为什么成立"),("shed light on the connection between the quantities","说明这些量之间的联系"),("make the argument's underlying logic comprehensible","把论证背后的逻辑讲明白")],
[("walk through an actual exercise including its final result","走一遍实际练习并给出最后结果"),("illustrate the method on a problem solved from start to finish","用一道从头解到尾的题演示方法"),("present a concrete derivation with no missing steps","呈现一个不省略步骤的具体推导")],
[("give me challenges to tackle without seeing the answers","给我一些看不到答案的挑战题"),("set several unfamiliar problems for me to attempt unaided","布置几道陌生题让我不靠提示尝试"),("let me try applying the technique on new unsolved tasks","让我在新的未解任务上尝试运用技巧")],
[("tell me which steps of the work I turned in need correction","告诉我交上的作业哪些步骤需要改正"),("evaluate the response I produced earlier","评价我先前写出的回答"),("show me where my attempted proof goes astray","指出我尝试的证明哪里走错了")],
[("put the upcoming lessons into a workable timetable","把接下来的课安排成可行的时间表"),("outline a path from introductory to advanced material","列出从入门材料到进阶材料的路线"),("divide the subject into successive learning stages","把学科分成连续的学习阶段")],
[("ascertain what I can recall before the next lesson","下节课前查明我能回忆起什么"),("measure my current proficiency with a short check","用一次简短检查衡量我现在的熟练程度"),("determine which foundations I have mastered","确定我已经掌握哪些基础")],
[("help me figure out what assistance I am seeking","帮我弄清我究竟在寻求什么帮助"),("help me specify a goal before choosing an activity","在选择活动前帮我明确目标"),("help me articulate my as yet undefined learning need","帮我表达尚未明确的学习需求")]]
FRAMES={
'fit':[
[("Please {x}.","请{x}。"),("I want you to {x}.","我想让你{x}。")],
[("Do not {x}.","不要{x}。"),("No need to {x}.","无需{x}。")],
[("Yesterday someone offered to {x}.","昨天有人提出{x}。"),("The earlier plan was to {x}.","先前的计划是{x}。")]],
'cal':[
[("Could you {x}?","能否{x}？"),("I'd like you to {x}.","我希望你{x}。")],
[("Please avoid trying to {x}.","请避免尝试{x}。"),("I don't need you to {x}.","我不需要你{x}。")],
[("We used to ask the tutor to {x}.","我们以前曾请辅导老师{x}。"),("The old notes suggested that someone should {x}.","旧笔记曾建议有人应该{x}。")]],
'dev':[
[("What I would appreciate now is for you to {x}.","我现在希望得到的帮助是你{x}。"),("Would it be possible for you to {x}?","能不能麻烦你{x}？")],
[("I'd prefer you left out the part where you {x}.","我希望你省去{x}的部分。"),("There is no reason for you to {x} this time.","这次你没必要{x}。")],
[("A colleague once recommended asking someone to {x}.","一位同学曾建议请人{x}。"),("For context, our original intention had been to {x}.","作为背景，我们原来的意图曾是{x}。")]]}
def render(pool,split,k,role,j,l):
    return FRAMES[split][role][j%2][l].format(x=pool[k][j%len(pool[k])][l])
def fitrows():
    return [dict(text=render(FIT,'fit',k,r,j,l),role=r,intent=k) for k in range(7) for r in range(3) for j in range(2) for l in range(2)]
def cases(pool,split,n,seed):
    rng=random.Random(seed);out=[];seen=set()
    for kind in ('single','multi','negation','context','mixed','ask'):
        for i in range(n):
            ks=rng.sample(range(6),2 if kind in ('multi','mixed') else 1)
            if kind=='ask':ks=[6]
            clauses=[(k,0,rng.randrange(6)) for k in ks]
            rest=[k for k in range(6) if k not in ks]
            if kind in ('negation','mixed'):clauses.append((rng.choice(rest),1,rng.randrange(6)))
            if kind in ('context','mixed'):clauses.append((rng.choice(rest),2,rng.randrange(6)))
            rng.shuffle(clauses)
            qs=[]
            for l in range(2):
                ss=[render(pool,split,k,r,j,l).rstrip('.。?？') for k,r,j in clauses]
                q=('; ' if l==0 else '；').join(ss)+('.' if l==0 else '。')
                # Prefix is metadata-like but visible; not a role or intent.
                q=(f'For lesson {i+1}: ' if l==0 else f'关于第{i+1}课：')+q
                qs.append(q)
            if tuple(qs) in seen:raise ValueError('DUPLICATE')
            seen.add(tuple(qs))
            for l,q in enumerate(qs):out.append(dict(group=f'{split}-{kind}-{i}',lang=l,kind=kind,text=q,truth=sorted(k for k in ks if k!=6)))
    return out
def segments(q):
    q=re.sub(r'^(?:For lesson \d+: |关于第\d+课：)','',q)
    return [s.strip(' .。?？') for s in re.split(r'[;；]',q) if s.strip(' .。?？')]
