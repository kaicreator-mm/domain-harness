"""Bounded polarity-aware segmenter; not a general linguistic parser."""
import re
def spans(q):
    q=q.strip()
    q=re.sub(r'^(?:rather than\b.+?,\s*please\s*|与其.+?，不如)', '', q,flags=re.I)
    # Keep internal 'and' inside noun phrases, split only if followed by an imperative.
    a=re.split(r'[;；。]|\s*,?\s+(?:then|also|finally)\s+|,\s*(?=then\b)|\s+and\s+(?=(?:give|show|organize|tell|set|find|check|explain|arrange|provide)\b)|，(?:然后|并且|另外|最后|而是)|；',q,flags=re.I)
    out=[]
    for s in a:
        s=s.strip(' ,.。!?？')
        s=re.sub(r'^(?:please\s+|instead\s+|just\s+|first\s+|then\s+|also\s+|finally\s+|请|而是|只要|然后|另外|最后|先)', '',s,flags=re.I).strip()
        if not s:continue
        if re.match(r"^(?:don.t\b|do not\b|no need to\b|skip\b|不要|无需|跳过)",s,flags=re.I):continue
        # Trailing restrictions on an otherwise positive request.
        s=re.split(r',\s*not whether\b|，而不是|，不要透露',s,maxsplit=1,flags=re.I)[0]
        if s:out.append(s)
    return out
