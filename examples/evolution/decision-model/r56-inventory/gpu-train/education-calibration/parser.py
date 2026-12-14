"""Conservative context and coordination handling, paired against previous parser."""
import re
def spans(q):
    q=re.sub(r'^(?:for (?:module|topic) \d+[:,]\s*|about lesson \d+:\s*|关于(?:模块|主题|第)\d+(?:课)?[：，]\s*)','',q,flags=re.I)
    q=re.sub(r'^(?:rather than\b.+?,\s*please\s*|与其.+?，不如)','',q,flags=re.I)
    parts=re.split(r'[;；。]|\s*,?\s+(?:then|also|finally)\s+|,\s*(?=then\b)|\s+and\s+(?=(?:give|show|organize|tell|set|find|check|explain|arrange|provide|make|clarify|unpack|present|demonstrate|evaluate|comment|review|build|sequence|plan|determine|assess|gauge|leave|let|walk|point|help|spell|take|illustrate|inspect|critique|chart|lay|probe|establish)\b)|，(?:然后|并且|并(?=安排|解释|展示|给|规划|检查|评价|说明|讲|制定|确定|提供|布置|点评|将|呈现|走|指出|让|用|在|标)|另外|最后|而是)',q,flags=re.I)
    out=[]
    for i,s in enumerate(parts):
        s=s.strip(' ,.。!?？')
        s=re.sub(r'^(?:please\s+|instead\s+|just\s+|first\s+|then\s+|also\s+|finally\s+|请|而是|只要|然后|另外|最后|先)','',s,flags=re.I).strip()
        if not s:continue
        if re.match(r"^(?:don.t\b|do not\b|no need to\b|skip\b|不要|无需|跳过)",s,flags=re.I):continue
        if i<len(parts)-1 and re.match(r'^(?:i (?:have already|wrote down|finished)|the previous class was|我已经|我昨天|我完成了|上一堂课)',s,flags=re.I):continue
        s=re.split(r',\s*not whether\b|，而不是|，不要透露',s,maxsplit=1,flags=re.I)[0]
        if s:out.append(s)
    return out
