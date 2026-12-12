"""Synthetic read-only information provenance, no actual schedules, tools or execution."""
# 4 source statuses: current verified applicable, superseded, other record, unverified.
F=[
[
[("The entry is the latest checked result for the requested item.","该条目是所查询事项的最新核查结果。"),("The entry was valid earlier but a newer result replaced it.","该条目此前有效，但已由新结果替代。"),("The entry is checked but describes a different item.","该条目已核查，但描述的是其他事项。"),("The entry is a proposed value and has not been checked.","该条目为拟议值，尚未经核查。")],
[("This is the verified value currently applicable to the queried record.","这是当前适用于所查询记录的已验证值。"),("This is the previous value, no longer applicable after revision.","这是修订后不再适用的旧值。"),("This is a verified value belonging to an unrelated record.","这是属于无关记录的已验证值。"),("This value is an estimate without the required verification.","这个值是未经必要验证的估计。")],
[("The source confirms the present value for this particular work entry.","来源确认此特定作业记录的当前值。"),("The source reports a value withdrawn after an update.","来源报告更新后已撤回的值。"),("The source confirms a value for another work entry.","来源确认另一作业记录的值。"),("The source contains a draft rather than a confirmed value.","来源包含草稿而非确认值。")],
[("The observation has been validated and concerns the current record.","观察已验证且涉及当前记录。"),("The validated observation predates the replacement record.","已验证观察早于替代记录。"),("The validated observation concerns a separate record.","已验证观察涉及另一记录。"),("The observation is still awaiting validation.","观察仍待验证。")],
[("The recorded value is current, verified, and refers to the requested entity.","记录值为当前已验证值，且指向所查询实体。"),("The recorded value is verified but belongs to an obsolete version.","记录值已验证，但属于废弃版本。"),("The recorded value is verified but refers to a different entity.","记录值已验证，但指向不同实体。"),("The recorded value is current in the draft but unverified.","记录值为当前草稿中的值，但未经验证。")],
[("The information was checked for the item under discussion and remains in force.","信息针对正在讨论的事项核查且仍有效。"),("The information was checked but is no longer in force.","信息曾经核查，但不再有效。"),("The information was checked for a different item.","信息针对其他事项核查。"),("The information remains a tentative assertion.","信息仍为暂定说法。")],
[("A completed check establishes this value as the active one for the requested record.","已完成核查确定此值是所查询记录的有效值。"),("A completed check establishes this as a former value replaced by a later one.","已完成核查确定此值为已被后续值替代的旧值。"),("A completed check establishes the value for another record only.","已完成核查仅确定其他记录的值。"),("The check needed to establish this value has not been completed.","确定该值所需核查尚未完成。")],
[("This confirmed result belongs to the selected record and has not been superseded.","此确认结果属于选定记录且尚未被替代。"),("This confirmed result belongs to the selected record but has been superseded.","此确认结果属于选定记录但已被替代。"),("This confirmed result belongs to a different selected record.","此确认结果属于其他选定记录。"),("This result belongs to the selected record but confirmation is pending.","此结果属于选定记录但确认仍待完成。")]
],
[
[("Review established the value for the requested entry and it is still the applicable one.","审查确定所查询条目的值，且仍为适用值。"),("Review established a value that has since been replaced.","审查确定的值此后已被替代。"),("Review established a value for a separate entry, not the requested one.","审查确定的是另一条目而非所查询条目的值。"),("Review has not established the proposed value yet.","审查尚未确定拟议值。")],
[("The checked source is in force for this exact record.","已核查来源对这条确切记录有效。"),("The checked source has been retired in favor of a newer version.","已核查来源已被新版本取代。"),("The checked source is in force for another record.","已核查来源对另一记录有效。"),("The source is awaiting checking before it can be used.","来源需等待核查后才可使用。")],
[("The result is verified against the item asked about and remains applicable.","结果已针对所问事项验证且仍适用。"),("The result is verified but pertains to a superseded state.","结果已验证，但涉及已被替代的状态。"),("The result is verified against a different item.","结果已针对另一事项验证。"),("The result is a claim with verification outstanding.","结果是一项尚待验证的说法。")],
[("This value has been confirmed as the current one for the subject of the query.","此值已确认为查询对象的当前值。"),("This value is retained as a historical record only.","此值仅作为历史记录保留。"),("This confirmed value concerns a different subject.","此确认值涉及其他对象。"),("This value is recorded provisionally, without confirmation.","此值未经确认，暂时记录。")],
[("The requested entity has a current validated value in this source.","该来源含有所查询实体的当前已验证值。"),("The requested entity's value in this source is obsolete.","该来源中所查询实体的值已过时。"),("The source contains a validated value for a distinct entity.","该来源包含不同实体的已验证值。"),("The source contains a possible value but validation is incomplete.","该来源包含可能值，但验证尚不完整。")],
[("The information refers to the correct record and the completed check is still valid.","信息指向正确记录，已完成核查仍有效。"),("The information refers to the correct record but the earlier check was superseded.","信息指向正确记录，但先前核查已被替代。"),("The information is valid for a record other than the one requested.","信息对所查询记录以外的记录有效。"),("The information refers to the correct record but the check is unfinished.","信息指向正确记录，但核查尚未结束。")]
],
[
[("The newest substantiated observation for the item named in the question is given here.","此处给出问题所指事项的最新有依据观察。"),("This substantiated observation is kept for comparison with its replacement.","此有依据观察仅保留用于与替代结果比较。"),("This substantiated observation belongs to a neighboring but distinct work record.","此有依据观察属于相邻但不同的作业记录。"),("The statement here is an anticipation of what an observation might show.","此处陈述是对观察可能结果的预期。")],
[("The record has passed its checks and this is its operative information.","记录已通过核查，此为其有效信息。"),("The record passed its checks in the past, but this information was subsequently withdrawn.","记录过去通过核查，但此信息后来已撤回。"),("The checks passed, but for a work record outside the question.","核查已通过，但针对问题之外的作业记录。"),("The record still needs checking; the information is not established.","记录仍需核查；信息尚未确定。")],
[("The information has been confirmed for the exact work item being discussed; no replacement is recorded.","信息已针对正在讨论的确切工作项确认；未记录替代信息。"),("The information has been confirmed before; a replacement is now recorded.","信息曾经确认；现已记录替代信息。"),("The information has been confirmed for a work item different from the one being discussed.","信息已针对不同于当前讨论的工作项确认。"),("Confirmation has not taken place for the information in this note.","此记录中的信息尚未确认。")],
[("The authoritative check identifies this as the applicable value for the inquiry.","权威核查确定此为本次询问的适用值。"),("The authoritative check identifies this as a value that applied before the latest revision.","权威核查确定此为最近修订之前适用的值。"),("The authoritative check identifies this as applicable elsewhere, not to the inquiry.","权威核查确定此值适用于别处而非本次询问。"),("The authoritative check is still outstanding, leaving this value hypothetical.","权威核查仍待完成，因此此值为假设。")],
[("Although older notes exist, the completed verification of the queried item supports this current entry.","尽管存在旧记录，所查询事项的已完成核验支持此当前条目。"),("Although verified at the time, this entry has been displaced by a later verified entry.","尽管当时经核验，此条目已被后续经核验条目替代。"),("Although verified, this entry relates to another item with a similar description.","尽管经核验，此条目关联描述相似的另一事项。"),("Although entered in the record, the statement has not undergone the required verification.","尽管已录入记录，该说法尚未经过必要核验。")],
[("The final checked result for this inquiry is contained in the entry.","条目包含本次询问的最终核查结果。"),("The entry contains a checked result that is explicitly marked as retired.","条目包含明确标记为已退役的核查结果。"),("The entry contains the final checked result for a separate inquiry.","条目包含另一询问的最终核查结果。"),("The entry contains a preliminary result awaiting a final check.","条目包含待最终核查的初步结果。")],
[("The value has evidence supporting its use for the record requested now.","该值有证据支持用于当前所查询记录。"),("The value has evidence of its former use, but its use now has been revoked.","该值有此前使用的证据，但当前使用已撤销。"),("The value has evidence supporting use for a different record only.","该值仅有支持用于其他记录的证据。"),("The value lacks evidence supporting its proposed use.","该值缺乏支持其拟议使用的证据。")],
[("The verified statement applies to the exact record and the present revision.","经验证陈述适用于确切记录和当前修订版。"),("The verified statement applies to an earlier revision only.","经验证陈述仅适用于先前修订版。"),("The verified statement applies to another record's current revision.","经验证陈述适用于另一记录的当前修订版。"),("The statement concerns the present revision but remains unverified.","陈述涉及当前修订版，但仍未经验证。")],
[("All necessary checks are complete, confirming this information for the record in the question.","所有必要核查已完成，确认此信息适用于问题中的记录。"),("All necessary checks were complete, but the resulting information has been replaced.","所有必要核查曾完成，但所得信息已被替代。"),("All necessary checks are complete for a record not named in the question.","所有必要核查针对问题未提及的记录完成。"),("Not all necessary checks are complete, so the information is provisional.","并非所有必要核查均已完成，因此信息为暂定。")],
[("The source describes the current accepted entry for the subject being queried.","来源描述当前查询对象的有效接受条目。"),("The source describes an entry that was accepted before a later change.","来源描述后续变化之前曾被接受的条目。"),("The source describes the current accepted entry for a different subject.","来源描述另一对象的当前有效接受条目。"),("The source describes an entry proposed for acceptance but not yet accepted.","来源描述拟议接受但尚未接受的条目。")]
]]
TOP=[[("record identifier","记录标识"),("reported processing duration","报告的处理时长")],[("stated prerequisite information","所述前置条件信息"),("reported duty interval","报告的值守区间")],[("record reference","记录引用"),("reported resource availability","报告的资源可用性")]]
def rows(split):
 s={'fit':0,'cal':1,'dev':2}[split];out=[]
 for j,f in enumerate(F[s]):
  for t,top in enumerate(TOP[s]):
   for l in (0,1):
    for k in range(4):
     out.append(dict(text=('Read-only query about '+top[l]+'. '+f[k][l]) if not l else ('只读询问'+top[l]+'。'+f[k][l]),label=k,lang=l,family=f'source-{s}-{j}',group=f'{s}-{j}-{t}-{l}'))
 return out
def scenarios(rr):
 groups={}
 for i,r in enumerate(rr):groups.setdefault(r['group'],{})[r['label']]=i
 out=[]
 for g,v in groups.items():
  assert set(v)==set(range(4))
  # Values are supplied structured fixture fields, not generated or inferred from text.
  for a,b in [(0,1),(2,0),(0,3),(1,2),(3,1),(2,3),(0,0),(0,0)]:
   same=len(out)%8==6
   vals=[0,0 if same else 1]
   gold=bind([a==0,b==0],vals)
   out.append(dict(indices=[v[a],v[b]],values=vals,label=gold,group=g))
 return out
def bind(eligible,values):
 got={v for ok,v in zip(eligible,values) if ok}
 return 2 if not got else 3 if len(got)>1 else next(iter(got))
def metric(rr,p):
 ss=scenarios(rr);q=[bind([p[i]==0 for i in r['indices']],r['values']) for r in ss]
 return dict(rows=len(ss),exact=sum(v==r['label'] for v,r in zip(q,ss)),wrongSpecific=sum(v<2 and v!=r['label'] for v,r in zip(q,ss)),statusExact=sum(r['label']==v for r,v in zip(rr,p)),falseEligible=sum(r['label']!=0 and v==0 for r,v in zip(rr,p)),currentRecall=sum(r['label']==v==0 for r,v in zip(rr,p)),currentCount=sum(r['label']==0 for r in rr),byAction=[sum(r['label']==v==k for r,v in zip(ss,q)) for k in range(4)])
