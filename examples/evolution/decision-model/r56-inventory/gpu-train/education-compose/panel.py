"""Original author-generated research phrases; disjoint new fit and utterance diagnostic."""
FIT=[
[("describe the fundamental notion in plain terms","把基本概念用浅显的话描述出来"),("make the logic of the topic clear to me","让我弄清这个主题的逻辑"),("tell me what this mathematical idea represents","告诉我这个数学概念代表什么"),("uncover the reason the relation holds","揭示这一关系成立的原因")],
[("show a specific exercise with the answer fully derived","展示一道具体练习的完整推导答案"),("work through a particular case all the way","从头到尾做一个具体案例"),("display a completed calculation with its steps","展示一项已完成的计算及其步骤"),("provide a fully solved illustration","给出一个完整解好的示例")],
[("set problems I can solve by myself","布置我可以自己解决的问题"),("supply tasks with the answers withheld","提供不公布答案的任务"),("give me a chance to try similar questions alone","让我独自试做相似题目"),("assign independent drills for this skill","布置这项技能的独立训练")],
[("mark the errors in the answer I submitted","标出我所提交答案中的错误"),("critique the solution I produced","评价我写出的解法"),("suggest corrections to my finished work","建议如何修正我已完成的作业"),("evaluate my written argument for mistakes","检查我写的论证是否有错误")],
[("lay out a weekly path for covering the subject","列出每周学习该学科的路线"),("organize successive lessons into a schedule","把连续课程整理成时间安排"),("sequence the topics for the next month","为下个月排列学习主题"),("design a staged roadmap to learn this material","设计学习材料的分阶段路线图")],
[("discover which ideas I have already retained","发现我已经记住哪些概念"),("find my present skill level with questions","用问题了解我目前的技能水平"),("check the limits of my existing knowledge","检查我已有知识的范围"),("determine what I can do before instruction","确定我在教学前能做什么")],
[("I would like help but have not chosen a goal","我想要帮助但还没有选择目标"),("I cannot say which assistance is needed yet","我还不能说出需要哪类协助"),("I have a concern without a definite task","我有个困惑但没有确定任务"),("I am not ready to specify what I want","我还没准备好说明想要什么")]
]
# Each row is a full natural request, no oracle spans used for inference.
PANEL=[
((0,),"Could you shed light on why this result follows?","能说说这个结果为什么能够推出吗？"),
((1,),"Take me through an actual problem from its statement to its answer.","带我从一道实际题目的题干走到答案。"),
((2,),"Leave me a few fresh questions to tackle independently.","留几道新题让我独立攻克。"),
((3,),"I wrote out my reasoning; tell me where it breaks down.","我写出了推理，请指出哪里出了问题。"),
((4,),"I'd like a route from the basics to the advanced material over a fortnight.","我想要一条两周内从基础学到进阶的路线。"),
((5,),"Probe what I remember before we begin the next topic.","开始下个主题前探查我记得哪些内容。"),
((),"I need support with this, but I haven't decided what kind.","我需要一些支持，但还没决定是哪一类。"),
((0,1),"Put the concept in ordinary language, then take one question through to its answer.","用通俗语言讲讲概念，然后把一道题推到答案。"),
((2,3),"Point out defects in the work I handed in; then set a few new problems for me to tackle alone.","指出我交上来的作业有哪些问题；然后给我几道独立完成的新题。"),
((4,5),"Find out my present ability first, then arrange the material into a series of lessons.","先摸清我现在的能力，然后把材料安排成一系列课程。"),
((0,2),"Tell me the reason behind the formula and give me a fresh problem to solve myself.","说说公式背后的理由，并且给我一道自己求解的新题。"),
((1,4),"Show one concrete calculation to completion; also map the rest of the course across the coming days.","完整展示一次具体计算；另外规划接下来几天的课程。"),
((3,5),"Inspect my written solution for mistakes, then test what I know before the next lesson.","检查我的书面解答有什么错误，然后在下节课前测试我会哪些内容。"),
((0,),"Don't give me a finished example; instead tell me what the concept means.","不要给我完整例题；而是讲讲这个概念的意思。"),
((2,),"Give me something new to solve by myself; no need to review my previous answer.","给我一道新题自己解；无需检查我之前的答案。"),
((4,),"Rather than check my current ability, please arrange a course sequence for me.","与其检查我现在的能力，不如帮我安排课程顺序。"),
((3,),"Please don't assign additional practice; just point out what is wrong with my attempt.","请不要布置额外训练；只要指出我的尝试哪里有错。"),
((1,5),"Don't prepare a study timetable; instead show a full calculation, then find out my starting level.","不要准备学习时间表；而是展示完整计算，然后摸清我的起点水平。"),
((0,4),"Explain how the ideas connect and organize a route for learning the rest; skip the exercises.","解释这些思想如何联系，并安排后续学习路线；跳过练习。"),
((2,),"Give me a question without revealing the solution.","给我一道题，不要透露解答。"),
((0,),"Make sense of the link between cause and effect.","讲明白原因和结果的联系。"),
((5,),"Check whether I understand the prerequisites, not whether I can finish the course.","检查我是否懂得先修知识，而不是能否学完课程。"),
((1,3),"Take a concrete question from start to finish, then tell me what went wrong in my own attempt.","把一道具体题从头做到尾，然后告诉我自己的尝试出了什么问题。"),
((0,2,4),"Describe the underlying idea; give me unsolved tasks; finally lay out a path for studying the topic.","说明背后的想法；给我未解的任务；最后列出学习这个主题的路线。"),
]
