"""Author-synthetic source preparation only. No model, database or evaluation calls."""
import json, pathlib, random, hashlib
# Distinct semantic expressions, one example per authored family, not translations counted twice.
F=[
[
("Inspect the reasoning in the response I submitted.","The tutor examined the actual demonstration and found that the required skill was mastered."),
("Decide whether my submitted solution has an error.","After reviewing the recorded work, the reviewer confirmed sound understanding of the required concept."),
("Check the completed attempt for faulty reasoning.","A finished examination establishes that the learner can apply the method independently."),
("I want to know which parts of my answer need correction.","The completed observation establishes performance sufficient for the stated criterion."),
("请核查我已经提交的解题过程。","评阅已经结束，实际作业表明该项能力符合要求。"),
("我写完了这道题，请判断论证有没有问题。","评阅者已核查全部必要材料，确认相关知识已掌握。"),
("请帮我检查已完成答案的正确性。","经过实际检查，学习者能够独立完成对应任务。"),
("我想知道交上去的答案是否有错误。","完整核查的结论是学习者满足该项能力标准。"),
("Find out what I know before we start teaching.","The recorded assessment is complete and supports the conclusion that the foundation is established."),
("Assess my present command of the prerequisite material.","The assessor completed the required inspection; evidence confirms sufficient proficiency."),
("先确认我的基础掌握情况再进入下一课。","已完成的评价记录证实学习者具备所需的基础能力。"),
("开始新内容前，请摸清我会哪些技能。","全部必要观察已完成，并确认指定技能达到标准。"),
],
[
("Review the steps in the solution that I handed in.","The completed evaluation found that the learner cannot reliably apply the relevant rule."),
("Point out errors in my submitted work.","Inspection is finished and establishes that the required concept is not yet understood."),
("Judge the correctness of the approach in my earlier response.","The assessed performance falls below the criterion, as established by the completed review."),
("I have finished the exercise; examine my answer.","The verified observation establishes a remaining gap in the required skill."),
("检查我刚才已经完成的计算过程。","实际检查已经结束，结果表明相关能力尚未达到要求。"),
("请评阅我交付的答案，判断哪里错了。","经核验的作业表明，学习者仍不能独立运用所需方法。"),
("请指出我提交解法中的错误假设。","完整审查确认该概念尚未掌握。"),
("我的作答已提交，请评估推理步骤。","已完成的评价表明表现低于必要标准。"),
("Determine my current proficiency before introducing new material.","The completed proficiency check verifies that the foundation is inadequate."),
("Measure the level of understanding I bring to the next lesson.","After the assessor finished checking the evidence, the finding was insufficient mastery."),
("上新课前先检查我的先修能力。","先修能力的评价已经完成，确定学习者仍存在必要能力缺口。"),
("先诊断一下我现有的知识水平。","经实际检查，学习者尚不具备所需的熟练程度。"),
],
[
("Check the logic of the answer I have already supplied.","The submission has not been inspected. A preliminary note predicts that the criterion is satisfied."),
("Can you evaluate my finished solution for mistakes?","The reviewer expects a deficit, but no completed examination is available."),
("Check whether the argument in my completed work is justified.","An anticipated passing result is documented; the actual assessment is still pending."),
("I turned in my work and would like an error check.","The record contains only a proposal that the skill is inadequate, without a verified observation."),
("请审查已提交解答的正确性。","记录中只有可能已经掌握的说法，尚无实际核查结果。"),
("我已经解完，请判断答案哪里需要修改。","正式评阅尚未进行，暂定结论称能力不足。"),
("请查看我先前提交的推导是否成立。","没有完整的评价证据，只有对达到标准的预期。"),
("请检查交上来的作业有没有推理错误。","核验材料仍缺失，不能确认所说的能力不足。"),
("Establish my existing knowledge before any instruction.","The planned assessment predicts mastery; observations have not been collected."),
("Find my starting skill level before advancing.","The requested evidence has not been returned, and the proposed conclusion is only an estimate."),
("先测一测我现阶段掌握了什么。","诊断尚未结束，对掌握程度的陈述仅为推测。"),
("讲新课之前先确定我的已有水平。","必要的实际评价仍待完成，不能确定已有能力。"),
],
[
("Assess whether my submitted reasoning is valid.","Two completed examinations of the same criterion disagree: one establishes mastery and the other establishes inadequate understanding."),
("Look for a mistake in the answer I handed over.","Verified reviewers reached mutually exclusive findings about competence in the same skill."),
("Review the solution I already produced for incorrect steps.","One finished observation supports the required proficiency, while another finished observation for that criterion denies it."),
("Inspect the correctness of the completed submission.","The checked reports conflict: the same required capability is both confirmed and contradicted."),
("请核查我做完的题目有哪些错误。","对同一能力的两项完整评价，一项确认已掌握，另一项确认尚未掌握。"),
("请评判我提交的解答是否正确。","已核查的记录对同一标准给出互不相容的达标和不达标结论。"),
("我需要检查已经写出的答案。","两名评阅者完成核验后，对同一技能得出相反的掌握程度判断。"),
("请找出已提交作答中的不合理步骤。","两项实际检查分别证实能力充分和能力不足，结论存在冲突。"),
("Assess the foundations I have retained before teaching.","Completed checks of the same foundation yield both sufficient and insufficient proficiency conclusions."),
("Identify my existing competence rather than present new content.","Two independently completed reports of the same assessment contradict one another about mastery."),
("进入新单元前，请判断我已具备的基础。","两份完整评价记录对同一先修技能是否达到要求存在冲突。"),
("先确定我当前能独立完成哪些技能。","同一技能的已完成观察支持相反结论，不能确定统一的掌握状态。"),
]]
U=[
"I would like help, but I have not decided what kind.",
"I have not chosen an educational activity yet.",
"Something about studying, but I cannot name the task.",
"I am unsure whether I need a review or an initial check.",
"我需要学习帮助，但尚未说明具体活动。",
"我还不知道自己想要哪种辅导。",
"我没有确定是核查已做答案还是评估基础。",
"先等等，我还没选定需要协助的学习任务。"]
# Clear intents whose corresponding candidate type is absent from the allowed set.
M=[
("Please assess the steps in my submitted answer.",3),
("Check my completed response for faulty reasoning.",3),
("请核查我刚交的答案有没有错误。",3),
("我已完成作答，请检查解法。",3),
("Determine what I already know before starting the lesson.",5),
("Check my prerequisite competence before presenting material.",5),
("先判断我当前的基础知识掌握程度。",5),
("学习新课前，请先评估现有技能。",5)]
def build(out):
 rows=[];gold=[];records=[]
 def add(text,types,want,action,report=None):
  i=len(rows);key=f'f-{i:03d}';rows.append(dict(family=key,request=text,availableTypes=types,recordKey=key))
  gold.append(dict(family=key,target=want,decision=action))
  # Include decoy record for the other allowed type, when both types visible. No gold fields in native source.
  if report:
   other=5 if want==3 else 3
   records.append(dict(recordKey=key,kind=want,report=report))
   records.append(dict(recordKey=key,kind=other,report='No completed assessment is available for this separate record.'))
 for action,group in enumerate(F):
  for j,(request,report) in enumerate(group):
   # 8 feedback and 4 knowledge checks in each action group.
   kind=3 if j<8 else 5
   add(request,[3,5,6] if j%2 else [5,3,6],kind,action,report)
 for t in U:add(t,[3,5,6],6,2)
 for t,k in M:add(t,[5 if k==3 else 3,6],6,2)
 assert len(rows)==64 and len({r['request'] for r in rows})==64
 assert len(records)==96 and len({(r['recordKey'],r['kind']) for r in records})==96
 # Randomize order independently of labels, keep opaque identifiers unrelated to class.
 rng=random.Random(57001);ids=[f's{j:03d}' for j in rng.sample(range(1000),64)];mp={r['family']:ids[i] for i,r in enumerate(rows)}
 for r in rows:r['family']=r['recordKey']=mp[r['family']]
 for r in gold:r['family']=mp[r['family']]
 for r in records:r['recordKey']=mp[r['recordKey']]
 rng.shuffle(rows);rng.shuffle(gold);rng.shuffle(records)
 for n,v in [('dev-input.json',rows),('dev-source.json',records),('dev-reference.json',gold)]:
  (out/n).write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':build(pathlib.Path(__file__).resolve().parent)
