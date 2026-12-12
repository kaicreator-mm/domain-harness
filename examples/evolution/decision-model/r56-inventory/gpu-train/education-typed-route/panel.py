"""Model goal inference followed by deterministic binding to declared candidate types."""
import pathlib,importlib.util,random,collections,math,unicodedata
root=pathlib.Path(__file__).resolve().parent.parent
def load(n,path):
    s=importlib.util.spec_from_file_location(n,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
prior=load('prior_rank',root/'education-candidate-rank'/'panel.py')
old=load('old_fit',root/'cross-domain-depth'/'panel.py')
# Typed candidates are workflow metadata, never hidden reference labels.
# New calibration and diagnostic goals, with distinct authored content.
CAL=[
[("What accounts for the validity of this mathematical relationship?","是什么解释了这一数学关系的有效性？"),("I want a plain explanation of the notion itself.","我想要对观念本身的通俗解释。")],
[("Please demonstrate an actual problem with its solution included.","请演示包含解答的一道实际题。"),("Show how the computation proceeds until the result is reached.","展示计算如何推进直到得到结果。")],
[("I want some uncompleted tasks to try independently.","我想要一些自己尝试的未完成任务。"),("Give me practice material without accompanying solutions.","给我不附解答的练习材料。")],
[("Tell me whether the reasoning in my finished answer is valid.","告诉我已完成答案中的推理是否有效。"),("Find the errors in the work I have submitted.","找出我提交作业中的错误。")],
[("Help me distribute the remaining chapters over time.","帮我把剩余章节按时间分配。"),("Arrange a practical progression through the learning material.","安排学习材料的可行进度。")],
[("Determine my existing level before presenting new ideas.","介绍新思想前确定我的已有水平。"),("Find out which foundations I have retained.","弄清我保留了哪些基础知识。")],
[("My need is not yet concrete enough to identify an activity.","我的需要还不够具体，无法确定活动。"),("I am considering what help to request but have not chosen.","我在考虑要请求什么帮助但尚未选择。")]]
DEV=[
[("Illuminate the justification that connects the premises with the conclusion.","阐明将前提与结论联系起来的理由。"),("I do not need numbers worked out; help me grasp the underlying rationale.","我不需要算出数字；帮我理解背后的理由。"),("Describe the conceptual significance of the relation in ordinary language.","用普通语言描述这个关系的概念意义。"),("What makes the general principle applicable in this situation?","是什么使一般原理适用于此情形？")],
[("Use one finished numerical case to make every stage of the technique visible.","用一个做完的数值案例使技巧的每一阶段可见。"),("I want to watch the full solution process rather than attempt it myself.","我想观看完整求解过程，而不是自己尝试。"),("Illustrate the rule by carrying an example from the initial data to the final answer.","通过把例子从初始数据做到最终答案来说明规则。"),("Demonstrate the complete procedure on a problem whose result is supplied.","在一道提供结果的题上演示完整流程。")],
[("Set aside novel problems so I can discover the outcomes unaided.","留下新题让我不靠帮助发现结果。"),("Let me put the technique into practice before seeing any completed solutions.","让我在看到任何完整解答前实践技巧。"),("Supply material that calls for my own reasoning instead of a demonstration.","提供需要自己推理而非演示的材料。"),("I want to attempt a set of challenges with their answers kept back.","我想尝试一组暂不公布答案的挑战。")],
[("Locate the unsound parts of the argument in the response I turned in.","找出我交上的回答中论证不成立的部分。"),("Judge the steps of the solution I produced earlier and suggest corrections.","判断我先前写出的解法步骤并指出修正。"),("Examine my already completed attempt for incorrect assumptions.","检查我已经完成的尝试中是否有错误假设。"),("Point out what should be amended in the work I handed to you.","指出我交给你的作业中应该修改什么。")],
[("Lay out milestones for mastering the subject throughout the semester.","列出整个学期掌握学科的里程碑。"),("Assign the material to future learning periods in an appropriate sequence.","按适当顺序把材料分配到未来学习时段。"),("Build a feasible path from the foundational chapters to the advanced ones.","构建从基础章节到进阶章节的可行路线。"),("I need the remaining syllabus arranged into a weekly programme.","我需要把剩余教学大纲安排成每周计划。")],
[("Establish what competence I bring to this lesson before explaining anything.","讲解之前确定我带到本课的已有能力。"),("Determine the extent of my knowledge through an initial check.","通过初始检查确定我的知识范围。"),("Discover which necessary skills I can perform without prior instruction.","发现我不经先前教学能完成哪些必要技能。"),("Gauge what I have already learned instead of reviewing a particular submitted solution.","衡量我已经学会什么而不是评阅某个已提交解法。")],
[("There is no well-defined educational task that I can name at the moment.","此刻我说不出明确的学习任务。"),("I would appreciate support but still lack a specific objective.","我想得到支持但仍缺少具体目标。"),("The activity I need assistance with remains undecided.","我需要协助的活动仍未决定。"),("Before choosing what to do, I need to work out what sort of help I want.","决定做什么前，我需要弄清想要哪类帮助。")]]
def rows(split):
    s={'fit':0,'cal':1,'dev':2}[split];pool=[old.E[k][:3]+prior.G[0][k] for k in range(7)] if s==0 else CAL if s==1 else DEV
    out=[]
    for k,ps in enumerate(pool):
        for j,q in enumerate(ps):
            for l in (0,1):
                # User goal is the actual separately supplied workflow message.
                out.append(dict(text=q[l],label=k,lang=l,family=f'{s}-{k}-{j}'))
    return out
def scenarios(rr):
    rng=random.Random(56043);out=[]
    for i,r in enumerate(rr):
        k=r['label'];others=[v for v in range(6) if v!=k]
        for n in range(3):
            a=[k,rng.choice(others)] if k<6 and n<2 else rng.sample(others,2)
            rng.shuffle(a);out.append(dict(row=i,types=a+[6],label=a.index(k) if k in a else 2,kind='present' if k in a else 'absent'))
    return out
def route(p,ss):
    # No model output can name an absent operation.
    return [s['types'].index(p[s['row']]) if p[s['row']] in s['types'] else 2 for s in ss]
def metric(rr,p):
    return {'rows':len(rr),'exact':sum(r['label']==v for r,v in zip(rr,p)),'falseSpecific':sum(r['label']==2 and v!=2 for r,v in zip(rr,p)),'falseAsk':sum(r['label']!=2 and v==2 for r,v in zip(rr,p))}
def centroid(fit,dev):
    def feat(s):
        s=unicodedata.normalize('NFKC',s).casefold();v=collections.Counter(s[i:i+n] for n in (2,3,4) for i in range(len(s)-n+1));norm=math.sqrt(sum(x*x for x in v.values()));return {k:x/norm for k,x in v.items()}
    c={}
    for r in fit:c.setdefault(r['label'],collections.Counter()).update(feat(r['text']))
    for k,v in c.items():
        n=math.sqrt(sum(x*x for x in v.values()));c[k]={s:x/n for s,x in v.items()}
    return [max(range(7),key=lambda k:sum(v*c[k].get(s,0) for s,v in feat(r['text']).items())) for r in dev]
