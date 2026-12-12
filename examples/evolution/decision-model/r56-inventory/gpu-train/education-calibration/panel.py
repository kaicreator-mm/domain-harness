"""Author-created calibration and new diagnostic expression pools, not independent references."""
import random,itertools,json
CAL=[
[("spell out the significance of this idea","说清这个思想有什么意义"),("help me see why the argument works","帮我看懂这个论证为什么成立"),("put the theoretical claim in accessible terms","用容易理解的语言说明理论主张")],
[("show the entire derivation for one concrete question","展示一道具体题的全部推导"),("take a sample calculation through to its final value","把一次示例计算做到最终数值"),("illustrate the procedure with an answered problem","用一道已经解答的问题说明步骤")],
[("set fresh problems for me to work through alone","出些新题让我独立完成"),("leave a few unanswered questions for me","留给我几道未作答的题"),("give me a drill without its answer","给我一项不附答案的训练")],
[("inspect my submitted work and identify errors","检查我提交的作业并指出错误"),("critique the steps in my completed solution","评价我已完成的解法步骤"),("tell me what to revise in my written response","告诉我书面回答哪些地方需要修改")],
[("arrange a series of study sessions in order","按顺序安排一系列学习时段"),("chart a schedule for reaching the advanced topics","规划学到进阶主题的时间安排"),("lay out the stages of my upcoming study","列出我接下来学习的各个阶段")],
[("probe my current grasp before proceeding","继续前探查我目前掌握的程度"),("find out which prerequisites I remember","查明我记得哪些先修内容"),("establish my present level of understanding","确定我当前的理解水平")],
[("I need assistance but cannot name the task","我需要协助但说不出是什么任务"),("I am unsure what kind of help I want","我不确定想要哪类帮助"),("my goal is still unclear to me","我自己还没有明确目标")]
]
DEV=[
[("make the meaning behind the equation accessible","把方程背后的含义讲得容易明白"),("explain what accounts for this pattern","解释形成这种规律的原因"),("unpack the intuition behind the conclusion","讲透这个结论背后的直观道理"),("clarify how these two ideas fit together","讲清这两个思想如何联系")],
[("show how one numerical problem is resolved step by step","展示一道数值题怎样逐步解出"),("walk through a concrete question including its final answer","走一遍具体题目并给出最终答案"),("demonstrate the whole procedure on an actual case","在一个实际案例上演示整个过程"),("present a complete worked calculation","呈现一次完整的解题计算")],
[("give me new exercises that I can attempt unaided","给我一些不靠提示尝试的新练习"),("provide a set of questions for independent solving","提供一组供独立求解的问题"),("set a challenge and keep the result hidden","布置一个挑战并保留结果不公布"),("let me practice on previously unseen problems","让我在没见过的问题上练手")],
[("point out weaknesses in the answer I already prepared","指出我已经准备好的答案有何不足"),("evaluate my own attempt and flag incorrect steps","评价我自己的尝试并标记错误步骤"),("comment on the reasoning I wrote down","点评我写下来的推理"),("review my response for errors and omissions","检查我的回答中的错误和遗漏")],
[("build a roadmap for covering the course in six weeks","制定六周学完课程的路线图"),("sequence the remaining material into study blocks","将剩余材料按顺序分成学习单元"),("organize a progression from basic to harder topics","安排从基础到较难主题的进度"),("plan the order and timing of the next lessons","规划后续课程的次序和时间")],
[("determine which concepts I can recall without prompts","确定哪些概念我能不靠提示回忆"),("assess what I already know before teaching anything new","在教授新内容前评估我已经会什么"),("check how much of the foundation I have mastered","检查我掌握了多少基础知识"),("gauge my present proficiency using a brief test","用简短测试衡量我目前的熟练程度")],
[("I could use some support but I have not formed a request","我需要一些支持但还没有形成请求"),("I have not figured out what to ask for","我还没想好要问什么"),("there is something I want help with but the goal is undefined","我有件事需要帮助但目标未明确"),("I cannot specify the assistance I need at this point","我现在还不能具体说明需要的帮助")]
]
def make(pool,seed,n):
    rng=random.Random(seed);rows=[];seen=set()
    # Fixed equal-sized six strata; language pairs share intent, not observations.
    for kind in ('single','multi','negation','context','triple','ask'):
        for j in range(n):
            ks=tuple(rng.sample(range(6),{'single':1,'multi':2,'negation':2,'context':1,'triple':3,'ask':0}[kind]))
            v=[rng.choice(pool[k]) for k in ks];neg=rng.choice(pool[rng.choice([k for k in range(6) if k not in ks])])
            if kind=='ask':
                a,b=pool[6][j%len(pool[6])];q=(f'About lesson {j+1}: {a}.',f'关于第{j+1}课：{b}。')
            elif kind=='single':q=(f'For topic {j+1}, please {v[0][0]}.',f'关于主题{j+1}，请{v[0][1]}。')
            elif kind=='multi':q=(f'{v[0][0].capitalize()}; then {v[1][0]}.',f'{v[0][1]}，并{v[1][1]}。')
            elif kind=='triple':q=(f'{v[0][0].capitalize()}; also {v[1][0]}; finally {v[2][0]}.',f'{v[0][1]}；另外{v[1][1]}；最后{v[2][1]}。')
            elif kind=='negation':q=(f'Do not {neg[0]}; instead {v[0][0]} and {v[1][0]}.',f'不要{neg[1]}；而是{v[0][1]}，并且{v[1][1]}。')
            else:
                ctx=[("I have already read the notes","我已经读完笔记"),("I wrote down some ideas yesterday","我昨天记下了一些想法"),("The previous class was difficult","上一堂课很难"),("I finished the assigned work","我完成了布置的作业")][j%4]
                q=(f'{ctx[0]}; please {v[0][0]}.',f'{ctx[1]}；请{v[0][1]}。')
            # deterministic unique contexts for repeated phrase combinations
            if q in seen:q=(f'For module {j+1}: {q[0]}',f'关于模块{j+1}：{q[1]}')
            assert q not in seen;seen.add(q)
            rows.extend(dict(group=f'{seed}-{kind}-{j}',lang=l,kind=kind,question=s,truth=sorted(ks)) for l,s in zip(('en','zh'),q))
    return rows
