"""Deterministic lexical baseline, independent of exact author phrase lookup."""
import re
from metrics import FIELDS
PATTERNS=[
 (r'\b(identifier|reference|identity|job name|item name|which job|task id|operation is called|work item name|distinguish the work)\b',r'编号|标识|工单身份|工作项名称|哪项工作|作业记录|作业的代号|工序叫什么'),
 (r'\b(duration|how long|processing time|time needed|elapsed time|length of the planned|number of hours)\b',r'工期|时长|需要多久|所需时间|花多少时间|占用多长时间|预留几个小时'),
 (r'\b(availability|available|machine is free|unoccupied|on hand|capacity|can be assigned)\b',r'可用|空闲|调配|产能|设备|人手|生产条件'),
 (r'\b(prerequisite|prerequisites|dependency|dependencies|completed first|preceding|predecessors|wait for|stands before)\b',r'前置|依赖|先完成|先行|等哪些工序|排在它之前'),
 (r'\b(shift window|working hours|work period|shift start|shift end|on duty|on-duty|hours in which)\b',r'班次时间|工作时段|工作时间段|班次起止|在岗|值守|开展这项作业'),
 (r'\b(deadline|completion date|latest finish|job is due|has to be done|delivery time|completion is late)\b',r'截止|要求完成日期|最迟完成|何时到期|时点前完成|最晚可以交付|逾期')
]
def predict(question):
 q=question.lower()
 # Remove the context prefix; only classify the requested information.
 q=re.split(r'[:,，：]',q,maxsplit=1)[-1]
 parts=re.split(r'[;；。.]|, not |，不要|\bthere is no need for\b',q)
 # Detect explicit negative scope, including trailing negated category.
 negative=[]
 if ', not ' in q:negative.append(q.split(', not ',1)[1]);q=q.split(', not ',1)[0]
 if '，不要' in q:negative.append(q.split('，不要',1)[1]);q=q.split('，不要',1)[0]
 if 'rather than ' in q and ', could' in q:negative.append(q.split('rather than ',1)[1].split(', could',1)[0]);q=q.split(', could',1)[1]
 if '与其说明' in q and '，不如明确' in q:negative.append(q.split('与其说明',1)[1].split('，不如明确',1)[0]);q=q.split('，不如明确',1)[1]
 pos=[]
 for s in re.split(r'[;；。.]',q):
    if re.search(r'^\s*(omit |do not include |leave out |there is no need for |省略|不包含|无需提供)|先不谈',s):negative.append(s)
    else:pos.append(s)
 def fields(x):
    return {f for f,(a,b) in zip(FIELDS,PATTERNS) if re.search(a,x) or re.search(b,x)}
 fs=fields(' '.join(pos))-fields(' '.join(negative))
 return {'ask':not fs,'focus':[f for f in FIELDS if f in fs]}
