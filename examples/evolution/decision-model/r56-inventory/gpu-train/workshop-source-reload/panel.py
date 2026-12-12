"""New source pairs: different authored source descriptions, inert typed values."""
F=[
[("For the item named in the inquiry, this entry is the one retained after the completed review.","对询问所指事项，本条目是完成审查后保留的条目。"),("For the item named in the inquiry, this entry is the version that the completed review replaced.","对询问所指事项，本条目是完成审查后被替换的版本。"),("The completed review retained this entry for an item other than the one named in the inquiry.","已完成审查为询问所指事项以外的另一事项保留本条目。"),("The review of this proposed entry for the named item is not finished.","针对所指事项拟议条目的审查尚未结束。")],
[("The record identifies the value as presently applicable following verification of the queried subject.","记录将此值标明为查询对象经核验后当前适用的值。"),("The record identifies the value as applicable only before the most recent verified amendment.","记录将此值标明为仅在最近已核验修订之前适用。"),("The record identifies the value as presently applicable to a subject not requested.","记录将此值标明为当前适用于未被查询的对象。"),("The record identifies this value as provisional until verification is complete.","记录将此值标明为核验完成之前的暂定值。")],
[("This note contains the checked observation that governs the inquiry, rather than the old observation.","本记录包含适用于本次询问的经核查观察，而非旧观察。"),("This note contains the old observation, rather than the checked observation that governs the inquiry.","本记录包含旧观察，而非适用于本次询问的经核查观察。"),("This note contains a checked observation that governs a separate inquiry.","本记录包含适用于另一询问的经核查观察。"),("This note anticipates an observation; it does not contain the checked observation.","本记录预期某项观察；并未包含经核查观察。")],
[("The queried entry and the verified entry coincide, and the latter is not obsolete.","所查询条目与经核验条目一致，后者未过时。"),("The queried entry and the verified entry coincide, but the latter is obsolete.","所查询条目与经核验条目一致，但后者已过时。"),("The queried entry and the verified entry do not coincide.","所查询条目与经核验条目并不一致。"),("The proposed entry coincides with the queried entry, but verification is missing.","拟议条目与所查询条目一致，但缺少核验。")],
[("The completed check of the relevant record identifies this as the value that still holds.","相关记录的已完成核查确定此为仍有效的值。"),("The completed check identifies this as the value that held until a subsequent correction.","已完成核查确定此为后续更正之前有效的值。"),("The completed check identifies this as the value that holds for an unrelated record.","已完成核查确定此为对无关记录有效的值。"),("A check is required to establish whether this value holds, and that check is incomplete.","确定此值是否有效需要核查，而核查尚未完成。")],
[("This is the established information for the subject of the question after the latest completed audit.","这是最近一次完成审计后问题对象的确定信息。"),("This is established information from the version prior to the latest completed audit.","这是最近一次完成审计之前版本的确定信息。"),("This is established information from an audited subject that is not the subject of the question.","这是经审计但并非问题对象的另一对象的确定信息。"),("This is information proposed for audit, not information established by a completed audit.","这是拟议送审信息，而非已完成审计确定的信息。")],
[("Despite the existence of earlier versions, this verified value is still accepted for the requested item.","尽管存在早期版本，此经核验值仍为所查询事项接受。"),("Despite having been verified, this value is now explicitly marked as superseded.","尽管曾经核验，此值现已明确标为被替代。"),("Despite having been verified, this value relates to a different requested item.","尽管经核验，此值关联其他查询事项。"),("Despite appearing in a formal note, this value has not been verified.","尽管出现在正式记录中，此值未经核验。")],
[("The result for the exact subject was checked and remains the value in effect.","确切对象的结果已核查，仍为生效值。"),("The result for the exact subject was checked but a later correction is in effect.","确切对象的结果曾核查，但后续更正已生效。"),("The result was checked and is in effect for a different subject.","结果已核查，且对其他对象生效。"),("The result for the exact subject is a supposition awaiting checking.","确切对象的结果是待核查的推测。")]
]
T=[("reported information identifier","所报告的信息标识"),("stated work interval","所述工作区间")]
def rows():
 out=[]
 for j,f in enumerate(F):
  for t,top in enumerate(T):
   for l in (0,1):
    for k in range(4):
     out.append(dict(text=('Information query concerning '+top[l]+'. '+f[k][l]) if not l else ('关于'+top[l]+'的信息询问。'+f[k][l]),label=k,lang=l,family=f'cross-source-{j}',group=[j,t,l]))
 return out
def bind(ok,values):
 got={v for o,v in zip(ok,values) if o}
 return 2 if not got else 3 if len(got)>1 else next(iter(got))
def scenarios(rr):
 groups={}
 for i,r in enumerate(rr):groups.setdefault(tuple(r['group']),{})[r['label']]=i
 out=[]
 for (j,t,l),a in groups.items():
  b=groups[((j+1)%len(F),t,l)]
  for k,(x,y) in enumerate([(0,1),(2,0),(0,3),(1,2),(3,1),(2,3),(0,0),(0,0)]):
   vals=[0,0 if k==6 else 1];out.append(dict(indices=[a[x],b[y]],values=vals,label=bind([x==0,y==0],vals)))
 return out
def metric(rr,p):
 ss=scenarios(rr);q=[bind([p[i]==0 for i in r['indices']],r['values']) for r in ss];swap=[bind([p[i]==0 for i in r['indices'][::-1]],r['values'][::-1]) for r in ss]
 return dict(rows=len(ss),exact=sum(v==r['label'] for v,r in zip(q,ss)),wrongSpecific=sum(v<2 and v!=r['label'] for v,r in zip(q,ss)),statusExact=sum(r['label']==v for r,v in zip(rr,p)),falseEligible=sum(r['label']!=0 and v==0 for r,v in zip(rr,p)),currentRecall=sum(r['label']==v==0 for r,v in zip(rr,p)),currentCount=sum(r['label']==0 for r in rr),orderParity=sum(a==b for a,b in zip(q,swap)),byAction=[sum(r['label']==v==k for r,v in zip(ss,q)) for k in range(4)])
