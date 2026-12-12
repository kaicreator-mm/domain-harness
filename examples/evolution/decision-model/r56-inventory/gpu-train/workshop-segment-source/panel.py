"""Visible fielded source descriptions; no authority or real operations."""
import importlib.util,pathlib,itertools
q=pathlib.Path(__file__).resolve().parent.parent/'workshop-factor-source'/'panel.py'
s=importlib.util.spec_from_file_location('prior_fit',q);old=importlib.util.module_from_spec(s);s.loader.exec_module(old)
# Only prior FIT families reused. New calibration and diagnostic phrase families.
F=[old.F[0],[
[("The referenced item is the object asked about.","引用事项是所询问对象。","The referenced item is not the object asked about.","引用事项并非所询问对象。"),("The entry has continuing validity.","条目具有持续有效性。","The entry has lost validity.","条目已失去有效性。"),("The check has reached its conclusion.","核查已得出结论。","The check has not reached its conclusion.","核查尚未得出结论。")],
[("The inquiry and the report refer to one entity.","询问和报告指向同一实体。","The inquiry and report refer to separate entities.","询问和报告指向不同实体。"),("No replacement is in force.","没有生效的替代条目。","A replacement is already in force.","替代条目已经生效。"),("The required review substantiates the information.","必要审查证实信息。","The required review has not substantiated the information.","必要审查尚未证实信息。")],
[("The description pertains to the requested entry.","描述涉及所查询条目。","The description pertains to an unrelated entry.","描述涉及无关条目。"),("The value belongs to the active version.","值属于有效版本。","The value belongs to the inactive version.","值属于无效版本。"),("The observation is confirmed by inspection.","观察经检查确认。","The observation is proposed ahead of inspection.","观察是检查前的拟议内容。")],
[("This is about the same work reference.","这是关于相同作业引用。","This is about a different work reference.","这是关于不同作业引用。"),("The record remains operative.","记录仍生效。","The record has ceased to be operative.","记录已停止生效。"),("Evidence supports the recorded result.","证据支持记录结果。","Evidence is absent for the recorded result.","记录结果缺少证据。")]
],[
[("The referenced subject falls within the exact question.","引用对象属于确切问题范围。","The referenced subject falls beyond the exact question.","引用对象超出确切问题范围。"),("This information is not a historical-only entry.","此信息并非仅供历史保留的条目。","This information is kept solely for historical comparison.","此信息仅为历史比较保留。"),("The investigation is over and supports the stated result.","调查已结束并支持所述结果。","The investigation remains unfinished despite the stated result.","尽管已有所述结果，调查尚未结束。")],
[("Both descriptions designate a single record.","两段描述指向同一记录。","The descriptions designate two distinct records.","两段描述指向两个不同记录。"),("The value is the one in effect today in the simulated record.","该值为模拟记录中当前生效值。","The value stopped being in effect after correction.","更正后该值已停止生效。"),("A completed examination justifies the statement.","已完成检查为陈述提供依据。","The statement is made without a completed examination.","陈述作出时没有已完成检查。")],
[("The subject described here is precisely the one sought.","此处描述的对象正是所查询对象。","The subject described here is a lookalike, not the one sought.","此处描述的是相似对象而非所查询对象。"),("There has been no withdrawal of this entry.","此条目没有被撤销。","There has been a withdrawal of this entry.","此条目已被撤销。"),("The conclusion rests on verified findings.","结论建立在经核验发现上。","The conclusion rests on an untested assumption.","结论建立在未经检验的假设上。")],
[("The report is relevant to the requested reference.","报告与所查询引用相关。","The report is relevant only to an alternative reference.","报告仅与其他引用相关。"),("The entry is the surviving value after revision.","条目为修订后保留值。","The entry is a value discarded during revision.","条目为修订时舍弃的值。"),("The necessary evidence review has finished.","必要证据审查已完成。","The necessary evidence review is still incomplete.","必要证据审查仍不完整。")],
[("The information source concerns the entity specified by the question.","信息来源涉及问题指定实体。","The information source concerns an entity excluded from the question.","信息来源涉及问题排除的实体。"),("This version continues to govern the record.","此版本继续适用于记录。","This version no longer governs the record.","此版本不再适用于记录。"),("The source's result has been established by checks.","来源结果已由核查确定。","The source's result has been asserted in advance of checks.","来源结果在核查前被声称。")],
[("The source reference resolves to exactly the requested item.","来源引用准确指向所查询事项。","The source reference resolves to a separate item.","来源引用指向另一事项。"),("No replacement has taken effect for this value.","此值尚无生效替代值。","A replacement has taken effect for this value.","此值已有生效替代值。"),("The documented verification is complete.","有记录的验证已完成。","The documented verification has not been completed.","有记录的验证尚未完成。")]
]]
HEAD=[("Record relation: ","记录关系："),("Version status: ","版本状态："),("Verification statement: ","核验陈述：")]
def rows(split):
 s={'fit':0,'cal':1,'dev':2}[split];out=[]
 for j,f in enumerate(F[s]):
  for l in (0,1):
   for bits in itertools.product((0,1),repeat=3):
    parts=[HEAD[k][l]+f[k][(0 if bits[k] else 2)+l] for k in range(3)]
    out.append(dict(text=' '.join(parts),parts=parts,bits=list(bits),label=int(all(bits)),family=f'fielded-{s}-{j}',lang=l,group=[j,l]))
 return out
bind=old.bind
scenarios=old.scenarios
metric=old.metric
