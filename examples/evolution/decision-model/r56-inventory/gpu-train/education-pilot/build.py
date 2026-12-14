"""New author-synthetic tutoring request intent, no student records or external content."""
import pathlib,json,random,itertools,hashlib,unicodedata,collections
P=pathlib.Path;root=P(__file__).resolve().parent
FIELDS=('concept_explanation','worked_example','practice_question','answer_feedback','learning_plan','knowledge_check')
# Each pool is a separate authored expression family. None is an independent reference.
LEX=[
[
[('explain the idea in simple language','用简单的话解释这个概念'),('clarify why the principle holds','说明这个原理为什么成立'),('define the unfamiliar term','解释陌生术语的含义'),('describe how the mechanism works','说明这个机制如何运作')],
[('show a fully worked example','展示一个完整的解题示例'),('demonstrate the solution step by step','逐步演示解法'),('walk me through a sample problem','带我走一遍例题'),('illustrate with a concrete solved case','用一个已解决的具体案例说明')],
[('give me problems to practice','给我一些练习题'),('prepare exercises for me to solve','准备让我自己做的练习'),('provide similar unsolved questions','提供类似的未解题目'),('let me rehearse with a new exercise','让我用一道新练习巩固')],
[('review my submitted answer','评阅我提交的答案'),('identify mistakes in my attempt','指出我的尝试有哪些错误'),('give feedback on my solution','对我的解法给出反馈'),('check where my reasoning went wrong','检查我的推理在哪一步出错')],
[('prepare a study plan','制定学习计划'),('organize my revision schedule','安排复习时间表'),('suggest a sequence of learning topics','建议学习主题的顺序'),('set milestones for my learning','设置学习里程碑')],
[('test my current understanding','测试我目前的理解程度'),('assess which concepts I have mastered','评估我掌握了哪些概念'),('diagnose gaps in my knowledge','诊断我的知识缺口'),('check my level before the lesson','在课程开始前检查我的水平')]
],
[
[('help me grasp the underlying reasoning','帮我弄懂背后的道理'),('unpack the meaning without technical shorthand','不用专业缩写讲清其中含义'),('make the relationship between these ideas clear','讲清这些想法之间的关系')],
[('let me watch how one complete solution is obtained','让我看一次完整解答是怎样推出来的'),('take a representative case from start to finish','把一个有代表性的案例从头做到尾'),('show what the method looks like in use','展示这个方法实际用起来是什么样')],
[('leave some tasks for me to tackle on my own','留几项任务让我独立完成'),('give me a chance to apply it unaided','给我机会不靠提示地运用它'),('set me something new to attempt after this','之后给我一道新的题试一试')],
[('tell me what to change in the response I wrote','告诉我写好的回答需要改哪里'),('point out the weak spots in what I have already done','指出我已经完成的内容有什么薄弱处'),('show me which steps of my own work need correction','告诉我自己的作答哪些步骤要纠正')],
[('map out what to cover over the coming weeks','规划接下来几周该学哪些内容'),('help me decide what to learn first and next','帮我决定先学什么再学什么'),('divide the material into manageable stages','把学习材料分成可以逐步完成的阶段')],
[('find out what I know before we proceed','继续之前先了解我会了什么'),('determine which parts of the subject I still lack','确定这门课哪些部分我还没掌握'),('establish my starting level with a brief probe','用简短探查确定我的起点水平')]
],
[
[('make this unfamiliar notion intelligible to me','让我能够理解这个陌生的观念'),('clarify the intuition that connects cause and result','讲透原因与结果之间的直觉联系'),('translate the abstract idea into plain reasoning','把抽象想法转成浅显的推理')],
[('demonstrate an entire problem being taken to its result','演示一个问题如何完整推导到结果'),('present one instance with every intermediate step supplied','给出一个实例并写出每个中间步骤'),('let me see the complete process on an actual sample','让我看一个实际样例的完整过程')],
[('supply a fresh challenge whose answer I work out myself','提供一道新挑战让我自己求出答案'),('give me independent application tasks without the solutions','给我独立应用任务但不附解答'),('set a task that lets me try the technique alone','布置一项让我独自尝试该技巧的任务')],
[('comment on the reasoning I have put down already','点评我已经写下来的推理'),('locate defects in the draft response I produced','找出我完成的回答草稿中的问题'),('tell me whether my previous attempt needs revision','告诉我之前的尝试是否需要修改')],
[('chart a route through the material from beginner to advanced','从入门到进阶规划材料的学习路径'),('spread the material across future sessions in a sensible order','将学习内容按合理顺序分配到后续各次课程'),('break the learning journey into achievable checkpoints','把学习过程拆成可以达到的检查点')],
[('establish my proficiency by probing what I can currently do','通过探查我目前能做到什么来确定熟练程度'),('measure the extent of my grasp before choosing the next lesson','决定下一课前衡量我的掌握范围'),('find out where my prior knowledge stops','找出我已有知识的边界')]
]]
CTX=[
[('lesson notes','课程笔记'),('tutorial meeting','辅导会议'),('weekly review','每周回顾'),('unit introduction','单元导入'),('self-study session','自学时段'),('class follow-up','课堂跟进'),('revision discussion','复习讨论'),('learning notebook','学习记录'),('topic review','主题回顾'),('practice session','训练时段'),('study discussion','学习交流'),('study check-in','学习沟通')],
[('next tutorial','下一次辅导'),('unit recap','单元回顾'),('individual study','个人自学'),('topic transition','主题过渡'),('course preparation','课程准备'),('reading session','阅读时段'),('lesson follow-up','课后跟进'),('revision meeting','复习交流')],
[('new module','新模块'),('upcoming session','即将进行的学习'),('independent review','自主回顾'),('learning checkpoint','学习检查点'),('topic workshop','主题研习'),('course reflection','课程反思'),('future tutorial','后续辅导'),('study preparation','学习准备')]
]
ASK=[
[('I need help but cannot specify what kind.','我需要帮助但还没说清哪一种。'),('Please clarify what I am asking; no goal is named.','请澄清我的请求；没有指定目标。'),('Can you assist with that unspecified matter?','能协助处理那个没明确的事项吗？')],
[('I cannot yet name the learning help I need.','我还说不清需要哪类学习帮助。'),('There is something I want to discuss, but no request is specified.','我想讨论一些事情，但没有提出具体请求。'),('I have not decided what to ask for.','我还没有决定要请求什么。')],
[('I am looking for help of an as yet unspecified kind.','我正在寻求某种尚未明确的帮助。'),('Could we clarify what assistance I want? No activity is named.','能先澄清我想要什么协助吗？我没指出具体活动。'),('I have a vague learning need but have not described it.','我有模糊的学习需求，但还没描述出来。')]]
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def build(pool,n,seed):
 rng=random.Random(seed);seen=set();groups=[];name=('fit','gate','dev')[pool]
 def add(fs,kind):
    for _ in range(3000):
      c=rng.choice(CTX[pool]);order=list(fs);rng.shuffle(order);v=[rng.choice(LEX[pool][i]) for i in order];a=' and '.join(x[0] for x in v);b='；'.join(x[1] for x in v)
      if kind=='ask':
        q=rng.choice(ASK[pool]);q=(f'For the {c[0]}: {q[0]}',f'关于{c[1]}：{q[1]}')
      elif kind=='negation':
        k=rng.choice([i for i in range(6) if i not in fs]);x,y=rng.choice(LEX[pool][k])
        q=[(f'For the {c[0]}: do not {x}. Instead, {a}.',f'关于{c[1]}：不要{y}。而是{b}。'),(f'In the {c[0]}: {a}; no need to {x}.',f'在{c[1]}中：{b}。无需{y}。'),(f'For the {c[0]}: rather than {x}, please {a}.',f'关于{c[1]}：与其{y}，不如{b}。')][pool]
      else:
        q=[(f'For the {c[0]}: please {a}.',f'关于{c[1]}：请{b}。'),(f'In the {c[0]}: could you {a}?',f'在{c[1]}中：能否{b}？'),(f'For the {c[0]}: what I need is to {a}.',f'关于{c[1]}：我想要的是{b}。')][pool]
      keys=[norm(x) for x in q]
      if len(set(keys))!=2 or any(x in seen for x in keys):continue
      seen.update(keys);gid=f'r56-education-{name}-{len(groups)+1:04d}'
      groups.append([dict(id=gid+'-'+l,group=gid,lang=l,slice=kind,question=q[i],target={'ask':not fs,'focus':[f for j,f in enumerate(FIELDS) if j in fs]}) for i,l in enumerate(('en','zh'))]);return
    raise ValueError('DUPLICATE')
 for _ in range(20 if pool==0 else 12):add(set(),'ask')
 for i in range(6):
    for _ in range(12 if pool==0 else 5):add({i},'single')
    for _ in range(10 if pool==0 else 5):add({i},'negation')
 for size in (2,3,4):
    for fs in itertools.combinations(range(6),size):
      if pool==0:
        for _ in range(4):add(set(fs),'multi')
      elif len(groups)<n-12 and rng.random()<.65:add(set(fs),'multi')
 while len(groups)<n:
    fs=set(rng.sample(range(6),rng.choice([2,3,4,5])));add(fs,'negation' if len(groups)%2==0 else 'multi')
 assert len(groups)==n
 rng.shuffle(groups);return [r for pair in groups for r in pair]
def main():
 fit=build(0,384,561215);gate=build(1,128,561216);dev=build(2,128,561217)
 rows=fit+gate+dev;assert len(rows)==1280 and len({norm(r['question']) for r in rows})==1280 and len({r['group'] for r in rows})==640
 for name,a in [('train',fit+gate),('dev',dev)]:
    f=root/(name+'.jsonl');f.write_text(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in a))
    print(name,len(a),hashlib.sha256(f.read_bytes()).hexdigest(),dict(collections.Counter(r['slice'] for r in a)))
if __name__=='__main__':main()
