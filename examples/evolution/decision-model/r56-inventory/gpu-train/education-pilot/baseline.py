"""Fixed lexical intent rules and train-only hashed character n-gram ridge."""
import re,unicodedata,hashlib
from metrics import FIELDS
PATTERNS=[
 (r'\b(explain|define|meaning|clarify|grasp|intelligible|intuition|abstract idea|underlying reasoning|mechanism|principle)\b',r'解释|含义|原理|理解|弄懂|讲清|讲透|直觉|机制|抽象'),
 (r'\b(worked example|sample problem|solved case|demonstrate|walk me through|complete solution|representative case|intermediate step|complete process)\b',r'例题|示例|演示|完整解答|完整过程|实例|样例|逐步演示|案例'),
 (r'\b(practice|exercise|exercises|unsolved|on my own|unaided|new challenge|independent application|try the technique|new to attempt)\b',r'练习|未解|独立完成|自己求|独自尝试|独立应用|新挑战|自己做|一道新的题'),
 (r'\b(feedback|submitted answer|my attempt|my solution|my reasoning|response i wrote|weak spots|my own work|draft response|previous attempt|already done)\b',r'反馈|评阅|我的解法|我的推理|作答|回答草稿|已经写|已经完成|尝试|纠正'),
 (r'\b(study plan|revision schedule|sequence of learning|milestones|coming weeks|learn first|manageable stages|route through|future sessions|learning journey)\b',r'学习计划|复习时间|学习主题|里程碑|接下来几周|先学|逐步完成|学习路径|学习过程|学习内容'),
 (r'\b(test my|assess|diagnose|mastered|check my level|what i know|starting level|proficiency|prior knowledge|my grasp|subject i still lack)\b',r'测试|评估|掌握|诊断|知识缺口|水平|起点|熟练程度|知识的边界')
]
def predict(q):
 q=re.split(r'[:：]',q.lower(),maxsplit=1)[-1]
 if re.search(r'unspecified|cannot specify|no goal is named|no request is specified|not decided what to ask|cannot yet name|no activity is named|have not described it|没说清|没有指定|没明确|说不清|没有提出具体|没有决定|尚未明确|没指出|没描述',q):return {'ask':True,'focus':[]}
 if 'rather than ' in q and ', please ' in q:q=q.split(', please ',1)[1]
 if '与其' in q and '，不如' in q:q=q.split('，不如',1)[1]
 parts=re.split(r'[.;。]|；|\bno need to\b',q);positive=[]
 for s in parts:
    if re.search(r'^\s*(do not|no need to|不要|无需)',s):continue
    positive.append(s)
 # Avoid accepting negated trailing clause after a delimiter.
 q=' '.join(positive)
 f=[f for f,(a,b) in zip(FIELDS,PATTERNS) if re.search(a,q) or re.search(b,q)]
 return {'ask':not f,'focus':f}
def lexical(rows):
 import torch
 x=torch.zeros((len(rows),2048),dtype=torch.float32)
 for i,r in enumerate(rows):
    s='^'+' '.join(unicodedata.normalize('NFKC',r['question']).casefold().split())+'$'
    for n in (2,3,4):
      for j in range(len(s)-n+1):
        h=int.from_bytes(hashlib.blake2s(s[j:j+n].encode(),digest_size=4).digest(),'little')
        x[i,h%2048]+=1 if h&2048 else -1
 return torch.nn.functional.normalize(x,dim=1)
