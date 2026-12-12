"""Original author-synthetic workshop information intent only, no external references."""
import pathlib,json,random,itertools,hashlib,unicodedata,collections
P=pathlib.Path;root=P(__file__).resolve().parent
FIELDS=('job_identity','duration_estimate','resource_availability','task_dependency','shift_window','due_time')
TRAIN=[
 [('the task identifier','任务编号'),('the job reference','工单标识'),('which job is meant','指的是哪项工作'),('the work item name','工作项名称')],
 [('the estimated duration','预计工期'),('how long the task takes','任务需要多久'),('the expected processing time','预计处理时长'),('the time needed to finish the work','完成工作所需时间')],
 [('resource availability','资源可用性'),('whether a machine is free','机器是否空闲'),('whether personnel are available','人员是否可用'),('the availability of tools','工具是否可用')],
 [('the prerequisite tasks','前置任务'),('what must be completed first','哪些事项需要先完成'),('the dependency list','依赖清单'),('the preceding work items','先行工作项')],
 [('the shift window','班次时间窗口'),('the working hours','工作时段'),('the permitted work period','允许的工作时间段'),('the shift start and end','班次起止时间')],
 [('the deadline','截止时间'),('the required completion date','要求完成日期'),('the latest finish time','最迟完成时点'),('when the job is due','工单何时到期')]
]
DEV=[
 [('which entry this refers to','对应哪条作业记录'),('the label used to distinguish the work','用来区分该作业的代号'),('what the operation is called','这道工序叫什么')],
 [('the elapsed time the operation would require','这道工序大概要花多少时间'),('the length of the planned operation','计划作业需要占用多长时间'),('the number of hours to set aside for it','应给这项作业预留几个小时')],
 [('whether someone and the necessary equipment can be assigned','人手和必要设备能否调配'),('whether the required capacity is unoccupied','所需产能有没有被占用'),('whether the required means are on hand','所需生产条件是否已经具备')],
 [('which operations it has to wait for','它必须等哪些工序结束'),('what stands before this operation in the sequence','在工序顺序中排在它之前的事项'),('the unfinished predecessors that constrain the start','限制开始时间的未完成先行事项')],
 [('the interval during which staff are on duty','人员在岗的时间区间'),('the hours in which this work can be performed','可以开展这项作业的几个小时'),('the applicable on-duty time bracket','适用的值守时间范围')],
 [('the point by which the work has to be done','这项作业必须在什么时点前完成'),('the final acceptable delivery time','最晚可以交付的时刻'),('the date after which completion is late','超过哪一天完成就算逾期')]
]
CONTEXT={
 'train':[('morning handoff','上午交接'),('workshop intake','车间受理'),('planning desk','计划台'),('daily worksheet','每日工作表'),('shift review','班次复核'),('draft register','草稿登记'),('team briefing','团队简报'),('job discussion','作业讨论'),('weekly checklist','周检查表'),('internal meeting','内部会议'),('handover note','交班记录'),('coordination sheet','协调表')],
 'dev':[('tomorrow briefing','明日简报'),('production board review','生产看板复查'),('next round coordination','下一轮协调'),('crew discussion','班组讨论'),('preparation note','准备记录'),('work summary','作业汇总'),('desk update','台账更新'),('planning review','计划复盘')]
}
ASK={
 'train':[('Please clarify that detail; I have not named it.','请澄清那个细节；我还没有指出具体内容。'),('I need the missing item, but I cannot say which.','我需要缺失的事项，但说不清是哪一项。'),('What about that thing we mentioned? No item is identified.','之前提到的那件事怎么样？没有明确具体事项。'),('Can you tell me the relevant detail? I did not specify it.','能告诉我相关细节吗？我没有明确所指。')],
 'dev':[('I have not decided what I need to know; please help clarify.','我还没决定需要了解什么，请帮我澄清。'),('There is an unspecified matter I want to check.','我想核实一件尚未明确的事情。'),('Could you identify what I should ask about? I give no specific subject.','能帮我确认该问什么吗？我没有提供具体主题。'),('I cannot name the information I am looking for.','我说不出自己要找的具体信息。')]
}
def norm(s):return ' '.join(unicodedata.normalize('NFKC',s).casefold().split())
def gen(split,n,seed):
 rng=random.Random(seed);seen=set();pairs=[];g=0
 lex=TRAIN if split=='train' else DEV
 def add(fs,kind):
    nonlocal g
    for _ in range(2000):
      c=rng.choice(CONTEXT[split]);o=list(fs);rng.shuffle(o)
      clauses=[rng.choice(lex[i]) for i in o]
      a=' and '.join(x[0] for x in clauses);b='、'.join(x[1] for x in clauses)
      style=rng.randrange(3)
      if kind=='ask':
        x,y=rng.choice(ASK[split]);q=(f'For the {c[0]}: {x}',f'关于{c[1]}：{y}')
      elif kind=='negation':
        k=rng.choice([i for i in range(6) if i not in fs]);x,y=rng.choice(lex[k])
        if split=='train':
          q=[(f'For the {c[0]}, omit {x}; report {a}.',f'在{c[1]}中，省略{y}；报告{b}。'),(f'In the {c[0]}, record {a}, not {x}.',f'在{c[1]}中，记录{b}，不要{y}。'),(f'For the {c[0]}, do not include {x}; I need {a}.',f'关于{c[1]}，不包含{y}；我需要{b}。')][style]
        else:
          q=[(f'For the {c[0]}, leave out {x}; what I actually need to know is {a}.',f'关于{c[1]}，{y}先不谈；我实际想了解的是{b}。'),(f'In the {c[0]}, I am asking about {a}. There is no need for {x}.',f'在{c[1]}中，我问的是{b}。无需提供{y}。'),(f'For the {c[0]}, rather than {x}, could you clarify {a}?',f'关于{c[1]}，与其说明{y}，不如明确{b}？')][style]
      elif split=='train':
        q=[(f'For the {c[0]}, record {a}.',f'在{c[1]}中，记录{b}。'),(f'In the {c[0]}, please report {a}.',f'在{c[1]}中，请报告{b}。'),(f'For the {c[0]}, I need to know {a}.',f'关于{c[1]}，我需要了解{b}。')][style]
      else:
        q=[(f'Before the {c[0]}, could you clarify {a}?',f'在{c[1]}之前，能否明确{b}？'),(f'To prepare the {c[0]}, help me establish {a}.',f'为准备{c[1]}，请帮我弄清{b}。'),(f'One thing remains to be clarified for the {c[0]}: {a}.',f'关于{c[1]}，还有事项需要明确：{b}。')][style]
      k=[norm(x) for x in q]
      if len(set(k))!=2 or any(x in seen for x in k):continue
      seen.update(k);g+=1;gid=f'r56-workshop-{split}-{g:04d}'
      pairs.append([dict(id=gid+'-'+l,group=gid,lang=l,slice=kind,question=q[i],target={'ask':not fs,'focus':[f for j,f in enumerate(FIELDS) if j in fs]}) for i,l in enumerate(('en','zh'))]);return
    raise ValueError('DUPLICATE_POOL')
 if split=='train':
    for _ in range(32):add(set(),'ask')
    for i in range(6):
      for _ in range(16):add({i},'single')
      for _ in range(12):add({i},'negation')
    for mask in range(1,64):
      fs={i for i in range(6) if mask&(1<<i)}
      if 2<=len(fs)<=4:
        for _ in range(6):add(fs,'multi')
    while len(pairs)<n:
      fs=set(rng.sample(range(6),rng.choice([2,3,4,5,6])));add(fs,'negation' if len(fs)<6 and len(pairs)%2==0 else 'multi')
 else:
    for _ in range(16):add(set(),'ask')
    for i in range(6):
      for _ in range(6):add({i},'single')
      for _ in range(6):add({i},'negation')
    while len(pairs)<n:
      fs=set(rng.sample(range(6),rng.choice([2,2,3,3,4,5])));add(fs,'negation' if len(pairs)%3==0 else 'multi')
 assert len(pairs)==n,(split,len(pairs),n)
 rng.shuffle(pairs)
 return [r for a in pairs for r in a]
def main():
 tr=gen('train',512,561213);de=gen('dev',128,561214)
 assert len({norm(x['question']) for x in tr+de})==1280
 assert not {r['group'] for r in tr}&{r['group'] for r in de}
 assert all(r['target']['ask']==(not r['target']['focus']) for r in tr+de)
 # Freeze train-only internal gate: last128 shuffled groups, no development read in fitting.
 for name,rows in [('train',tr),('dev',de)]:
    f=root/(name+'.jsonl');f.write_text(''.join(json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n' for x in rows))
    print(name,len(rows),hashlib.sha256(f.read_bytes()).hexdigest(),dict(collections.Counter(r['slice'] for r in rows)))
if __name__=='__main__':main()
