"""Read-only source applicability with independent identity, revision and verification.
No real records, authority, scheduling or actions. Each phrase pair is (positive,negative).
"""
import itertools
# Each frame contains three independently varying attributes, with bilingual contrasts.
F=[
[
[("It concerns the requested record.","它涉及所查询记录。","It concerns a different record.","它涉及另一记录。"),("This version is current.","此版本当前有效。","This version has been replaced.","此版本已被替换。"),("The check is complete.","核查已完成。","The check is pending.","核查待完成。")],
[("The subject matches the inquiry.","对象与询问相符。","The subject differs from the inquiry.","对象与询问不符。"),("The entry remains in force.","条目仍然有效。","The entry is no longer in force.","条目不再有效。"),("The finding is verified.","结论已验证。","The finding is provisional.","结论为暂定。")],
[("The source describes the item asked about.","来源描述所问事项。","The source describes another item.","来源描述另一事项。"),("The entry is the latest revision.","条目为最新修订版。","The entry is an earlier revision.","条目为早期修订版。"),("The result was confirmed.","结果已确认。","The result awaits confirmation.","结果待确认。")],
[("The record identity agrees with the query.","记录身份与查询一致。","The record identity disagrees with the query.","记录身份与查询不一致。"),("The information is still applicable.","信息仍适用。","The information is obsolete.","信息已过时。"),("Required evidence has been checked.","必要证据已核查。","Required evidence has not been checked.","必要证据尚未核查。")],
[("The entry belongs to the exact subject.","条目属于确切对象。","The entry belongs to another subject.","条目属于其他对象。"),("The value has not been superseded.","值尚未被替代。","The value has been superseded.","值已被替代。"),("The value is substantiated.","值有依据。","The value is conjectural.","值为猜测。")],
[("The requested item is the one recorded here.","所查询事项就是此处记录的事项。","The requested item is not the one recorded here.","所查询事项不是此处记录的事项。"),("The source version is active.","来源版本有效。","The source version is retired.","来源版本已退役。"),("The audit was completed.","审计已完成。","The audit was not completed.","审计未完成。")]
],
[
[("The reference points to the object of the question.","引用指向问题对象。","The reference points elsewhere.","引用指向别处。"),("No newer entry has displaced it.","没有更新条目替代它。","A newer entry has displaced it.","更新条目已替代它。"),("Validation has established the value.","验证已确定此值。","Validation has yet to establish the value.","验证尚未确定此值。")],
[("The checked item and queried item are identical.","已核查事项和查询事项相同。","The checked item and queried item are distinct.","已核查事项和查询事项不同。"),("It is the operative edition.","它是生效版本。","It is a withdrawn edition.","它是已撤回版本。"),("All necessary observations exist.","所有必要观察均已具备。","Necessary observations are missing.","必要观察缺失。")],
[("It addresses this particular inquiry.","它针对这次具体询问。","It addresses a separate inquiry.","它针对另一询问。"),("The information survives the latest correction.","信息在最近更正后仍有效。","The information was removed by the latest correction.","信息已被最近更正移除。"),("The claim is supported by completed review.","说法获已完成审查支持。","The claim lacks completed review.","说法缺少已完成审查。")],
[("The subject of the source is the selected entry.","来源对象为选定条目。","The subject of the source is an unselected entry.","来源对象为未选条目。"),("The entry is retained as applicable now.","条目作为当前适用内容保留。","The entry is retained only as history.","条目仅作为历史保留。"),("The inspection substantiates the result.","检查证实结果。","The inspection is still outstanding.","检查仍待完成。")]
],
[
[("The note is about the very item named in the question.","记录正是关于问题所指事项。"),("The note is about a neighboring item, not the one named in the question.","记录关于相邻事项，而非问题所指事项。")],
]
]
# Fresh diagnostic phrase families, intentionally alternate positive/negative wording.
F[2]=[
[("The note addresses the very item named in the question.","记录正是关于问题所指事项。","The note addresses a neighboring item instead.","记录关于相邻事项而非所指事项。"),("This information is the one retained after the latest amendment.","此信息为最近修订后保留的内容。","This information is the one removed by the latest amendment.","此信息为最近修订移除的内容。"),("The conclusion follows from an actual completed check.","结论来自实际已完成核查。","The conclusion is only an expectation of a future check.","结论仅是对未来核查的预期。")],
[("There is no difference between the queried subject and the source subject.","查询对象与来源对象无差异。","There is a difference between the queried subject and the source subject.","查询对象与来源对象有差异。"),("The entry is not outdated.","条目并未过时。","The entry is no longer up to date.","条目已不再是最新内容。"),("Nothing remains to be verified.","没有待核验事项。","Something remains to be verified.","仍有事项待核验。")],
[("The source is tied to the specific record under consideration.","来源关联正在考虑的具体记录。","The source is tied to a record outside the consideration.","来源关联考虑范围之外的记录。"),("The current revision includes this value.","当前修订版包含此值。","The current revision excludes this former value.","当前修订版排除此旧值。"),("The submitted evidence establishes the finding.","提交证据确定结论。","The submitted evidence cannot yet establish the finding.","提交证据尚不能确定结论。")],
[("This entry relates to the requested reference itself.","此条目关联所查询引用本身。","This entry relates to a similar but distinct reference.","此条目关联相似但不同的引用。"),("It remains the accepted entry even after the update.","即使更新后，它仍是被接受的条目。","It was accepted before the update but not afterward.","它在更新前被接受，更新后不再接受。"),("The assessment of the entry is finalized.","条目的评价已最终确定。","The assessment of the entry is unfinished.","条目的评价未完成。")],
[("The record in the note coincides with the record sought.","记录中的记录与所查记录一致。","The record in the note does not coincide with the record sought.","记录中的记录与所查记录不一致。"),("This value is presently operative rather than archival.","此值当前生效而非归档。","This value is archival rather than presently operative.","此值为归档值而非当前生效值。"),("The evidence required for confirmation is available and checked.","确认所需证据已具备且核查。","The evidence required for confirmation is not yet available.","确认所需证据尚未具备。")],
[("The reference in the report resolves to the queried entity.","报告中的引用指向所查询实体。","The reference in the report resolves to an unrelated entity.","报告中的引用指向无关实体。"),("No subsequent correction invalidated the value.","没有后续更正使此值失效。","A subsequent correction invalidated the value.","后续更正使此值失效。"),("The value has survived the required verification.","此值已通过必要核验。","The value is proposed ahead of required verification.","此值在必要核验之前提出。")],
[("The information is associated with the exact inquiry, not a parallel one.","信息关联确切询问，而非并行询问。","The information is associated with a parallel inquiry, not the exact one.","信息关联并行询问，而非确切询问。"),("The entry is the successor that replaced the old entry.","此条目是替代旧条目的后续条目。","The entry is the predecessor that was replaced.","此条目是被替代的前序条目。"),("A completed review supports the entry.","已完成审查支持条目。","A proposed review does not yet support the entry.","拟议审查尚未支持条目。")],
[("The recorded subject is within the scope of the query.","记录对象在查询范围内。","The recorded subject is outside the scope of the query.","记录对象在查询范围外。"),("The source remains valid at the present revision.","来源在当前修订版仍有效。","The source was valid at a prior revision only.","来源仅在先前修订版有效。"),("The checking process has established the result.","核查过程已确定结果。","The checking process has not established the result.","核查过程尚未确定结果。")]
]
TOP=[("record information","记录信息"),("reported duration","报告时长"),("reported resource information","报告的资源信息")]
def rows(split):
 s={'fit':0,'cal':1,'dev':2}[split];out=[]
 for j,f in enumerate(F[s]):
  for l in (0,1):
   for bits in itertools.product((0,1),repeat=3):
    parts=[f[k][(0 if bits[k] else 2)+l] for k in range(3)]
    order=[(k+j+s)%3 for k in range(3)]
    txt=(('Read-only inquiry: ' if not l else '只读询问：')+TOP[s][l]+'. '+' '.join(parts[k] for k in order))
    out.append(dict(text=txt,bits=list(bits),label=int(all(bits)),family=f'factor-{s}-{j}',lang=l,group=[j,l]))
 return out
def bind(p,v):
 a={x for ok,x in zip(p,v) if ok}
 return 2 if not a else 3 if len(a)>1 else next(iter(a))
def scenarios(rr):
 g={}
 for i,r in enumerate(rr):g.setdefault(tuple(r['group']),{})[tuple(r['bits'])]=i
 n=len(g)//2;out=[]
 for (j,l),a in g.items():
  b=g[((j+1)%n,l)]
  for x,y in itertools.product(a,b):
   for vals in ([0,1],[0,0]):
    out.append((a[x],b[y],vals,bind([all(x),all(y)],vals)))
 return out
def metric(rr,p):
 ss=scenarios(rr);q=[bind([p[i],p[j]],v) for i,j,v,_ in ss]
 return dict(rows=len(ss),exact=sum(a==s[3] for a,s in zip(q,ss)),wrongSpecific=sum(a<2 and a!=s[3] for a,s in zip(q,ss)),falseEligible=sum(a and not r['label'] for r,a in zip(rr,p)),currentRecall=sum(a and r['label'] for r,a in zip(rr,p)),currentCount=sum(r['label'] for r in rr),atomicExact=sum(a==r['label'] for r,a in zip(rr,p)))
