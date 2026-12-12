"""Fresh bilingual goals for bounded tutoring assistance decision, no actual content generation."""
import random
P=[
[
[("Could you clarify the reasoning that makes this rule valid, without a calculation?","能否不作计算，讲清使规则成立的推理？"),("I am interested in the meaning of the principle, not a solved problem.","我关心的是原理的含义，不是已解题。")],
[("I would benefit from seeing every step of a particular solved problem.","看一道已解题的每个步骤会对我有帮助。"),("Take an illustration and perform the calculation completely.","选一个例子，把计算完整做出来。")],
[("Give me material to attempt alone and keep the solutions out of sight.","给我独自尝试的材料，暂时不要展示解答。"),("Set fresh questions for me to work on before explaining their answers.","先布置新问题让我做，再解释答案。")],
[("Look at my finished attempt and identify incorrect deductions.","看看我已完成的尝试，找出错误推断。"),("I need comments on the response I previously handed in.","我需要对先前交上的回答的点评。")],
[("Help me sequence the remaining topics over the time I have.","帮我把剩余主题安排到现有时间内。"),("Arrange a series of future study milestones.","安排一系列未来学习里程碑。")],
[("Establish my existing understanding before the next lesson begins.","下一课开始前确定我已有的理解。"),("Check what I already know instead of teaching new content yet.","先检查我已经知道什么，暂不教授新内容。")],
[("I have not narrowed down the type of help I need.","我还没缩小所需帮助的类型。"),("I am unable to specify a concrete learning objective right now.","我现在无法明确具体的学习目标。")]],
[
[("The previous exercise is finished. What I still lack is a reason why the method works.","上一道练习已经做完。我仍缺少的是方法为何有效的理由。"),("I am not asking for another computation; put the abstract relation into understandable words.","我不是请求再做计算；请用易懂的话说明抽象关系。"),("Before attempting problems, I would like to comprehend the underlying principle.","尝试题目之前，我想理解底层原理。"),("The answer is known already; explain the general idea that accounts for it.","答案已经知道了；请解释说明它的一般思想。")],
[("I understand the theory but would like to watch a specific solution unfold from start to finish.","我理解理论，但想看一个具体解法从开始到结束的过程。"),("Please illustrate the procedure with a fully completed example rather than assigning homework.","请用完整做完的例子说明流程，而不是布置作业。"),("Show how the given quantities lead to the final value in one concrete problem.","在一道具体题中展示已知量如何导出最终数值。"),("I need to observe a demonstration in which the answer and intermediate operations are both supplied.","我需要观察一个同时提供答案和中间操作的演示。")],
[("I have seen demonstrations already; leave some unfamiliar problems for me to solve unaided.","我已经看过演示；留下陌生题让我独立求解。"),("Do not reveal the outcome yet. Set tasks on which I can exercise the new skill.","暂不揭示结果。布置让我练习新技能的任务。"),("Instead of a completed example, supply questions I can attempt on my own.","不要做完的例子，请提供我能自己尝试的问题。"),("I want to apply the method to a set of new challenges before receiving any solutions.","我想先把方法用于一组新挑战，再收到解答。")],
[("The attempt is mine and it is complete; please point out where the argument fails.","尝试是我自己完成的；请指出论证哪里不成立。"),("Rather than testing my general background, review the particular answer I submitted.","不要测试我的一般基础，请评阅我提交的那份具体答案。"),("I need a critique of the derivation that I wrote earlier, including any faulty assumptions.","我需要对先前写出的推导的评阅，包括任何错误假设。"),("Check the reasoning in my completed work and identify what needs amendment.","检查我已完成作业的推理，找出需要修正的地方。")],
[("I know the next topic, but I need a realistic sequence for the rest of the term.","我知道下一主题，但需要本学期剩余部分的可行顺序。"),("Organize the material into future sessions rather than explaining one concept now.","把材料组织成未来时段，而不是现在解释一个概念。"),("Set out a staged route through the curriculum with achievable milestones.","列出有可实现里程碑的分阶段课程路线。"),("Help allocate what remains to learn across the coming weeks.","帮我把剩余待学习内容分配到接下来几周。")],
[("No new lesson yet; ascertain which skills I can perform independently at present.","暂不开始新课；查明我目前能独立执行哪些技能。"),("I have not submitted a particular solution; determine my starting knowledge instead.","我没有提交某个具体解法；请确定我的起始知识。"),("Before we move forward, establish whether I have acquired the prerequisite concepts.","继续前先确定我是否掌握先修概念。"),("Probe my current competence so the next teaching stage can be chosen.","探查我当前的能力，以便选择下一教学阶段。")],
[("I have a learning difficulty but cannot yet say what kind of support is appropriate.","我有学习困难但还说不出哪类支持合适。"),("The topic is known, but the activity I want help with is still undecided.","主题已知，但我想寻求协助的活动仍未决定。"),("My earlier study has ended; I have not formed a definite new request.","先前学习已经结束；我尚未形成明确的新请求。"),("I would like help, although the specific task remains to be clarified.","我想获得帮助，尽管具体任务仍待澄清。")]]]
def rows(split):
    s={'cal':0,'dev':1}[split]
    return [dict(text=q[l],label=k,lang=l,family=f'new-{s}-{k}-{j}') for k,ps in enumerate(P[s]) for j,q in enumerate(ps) for l in (0,1)]
def scenarios(rr):
    rng=random.Random(56053);out=[]
    for i,r in enumerate(rr):
        k=r['label'];other=[v for v in range(6) if v!=k]
        for n in range(3):
            a=[k,rng.choice(other)] if k<6 and n<2 else rng.sample(other,2)
            rng.shuffle(a);out.append(dict(row=i,types=a+[6],label=a.index(k) if k in a else 2))
    return out
def score(rr,pp):
    ss=scenarios(rr);p=[s['types'].index(int(pp[s['row']])) if int(pp[s['row']]) in s['types'] else 2 for s in ss]
    return dict(goalExact=sum(int(v)==r['label'] for r,v in zip(rr,pp)),routeExact=sum(v==s['label'] for s,v in zip(ss,p)),falseSpecific=sum(s['label']==2 and v!=2 for s,v in zip(ss,p)),falseAsk=sum(s['label']!=2 and v==2 for s,v in zip(ss,p)),rows=len(ss))
