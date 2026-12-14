"""New author-generated clause-role contrasts. No existing diagnostic rows."""
import re,json,itertools
FIT=[
("explain how the principle arises","解释这个原理如何产生"),
("clarify the significance of the formula","讲清这个公式的意义"),
("demonstrate a solved exercise","演示一道已解的练习"),
("show the full solution of a sample question","展示示例题的完整解法"),
("give me new problems to solve","给我新的问题来求解"),
("prepare questions for independent practice","准备供独立练习的问题"),
("review my written solution","评阅我的书面解法"),
("identify mistakes in my answer","指出我答案中的错误"),
("arrange a study sequence","安排学习顺序"),
("outline the coming lessons","列出接下来的课程"),
("check my current knowledge","检查我目前的知识"),
("assess what I already understand","评估我已经理解什么")]
TEST=[
("put the reasoning behind the theorem in plain words","用通俗的话说出定理背后的推理"),
("make the relation between the two quantities intelligible","让两个量之间的关系容易理解"),
("take a particular example through every calculation","把一个具体例子做完所有计算"),
("illustrate an answered question from beginning to end","从头到尾展示一道已解的问题"),
("supply tasks that I can tackle without hints","提供我不靠提示就能尝试的任务"),
("set fresh challenges and leave their results undisclosed","设置新挑战并暂不公布结果"),
("point out faults in the argument I handed in","指出我提交的论证中的缺陷"),
("evaluate the steps in my completed response","评价我已完成回答的步骤"),
("map out a progression through the material","规划逐步学完材料的路线"),
("organize the remaining topics across the next weeks","把剩余主题安排到后面几周"),
("probe the limits of my retained knowledge","探查我还记得的知识范围"),
("determine my level before any new instruction","在教授新内容前确定我的水平")]
# 0 active request, 1 explicitly excluded, 2 background/not a current request.
TRAIN_FRAMES=[
[("Please {x}.","请{x}。"),("I want you to {x}.","我想让你{x}。"),("Could you {x}?","能否{x}？")],
[("Do not {x}.","不要{x}。"),("No need to {x}.","无需{x}。"),("I don't want you to {x}.","我不想让你{x}。")],
[("Yesterday I asked someone to {x}.","昨天我曾请别人{x}。"),("The earlier plan was to {x}.","先前的计划是{x}。"),("My classmate wanted to {x}.","我的同学曾想{x}。")]]
TEST_FRAMES=[
[("What I need now is for you to {x}.","我现在需要的是你{x}。"),("I'd appreciate it if you could {x}.","如果你能{x}我会很感激。"),("Would you mind taking time to {x}?","能麻烦你抽时间{x}吗？"),("Let's have you {x} this time.","这次就请你{x}吧。")],
[("I would rather you didn't {x}.","我宁愿你别{x}。"),("Please refrain from trying to {x}.","请避免尝试{x}。"),("Leave out the part where you would {x}.","省略你要{x}的部分。"),("It isn't necessary for you to {x}.","你没有必要{x}。")],
[("Last week the tutor offered to {x}.","上周辅导老师曾提出{x}。"),("A note in the old workbook suggests that someone could {x}.","旧练习册上的一条笔记建议有人可以{x}。"),("We previously discussed whether to {x}.","我们之前讨论过是否{x}。"),("For reference, the original assignment was to {x}.","供参考，原来的作业是{x}。")]]
def build(phrases,frames,split):
    return [dict(id=f'{split}-{i}-{k}-{j}-{l}',family=f'{split}-{i}-{j}',lang=l,role=k,question=f[lidx].format(x=p[lidx])) for i,p in enumerate(phrases) for k,fs in enumerate(frames) for j,f in enumerate(fs) for lidx,l in enumerate(('en','zh'))]
def d0(s):
    s=s.casefold()
    if re.search(r"^(?:do not|no need|i don't want|please refrain|i would rather|leave out|it isn't necessary|不要|无需|我不想|我宁愿|请避免|省略|你没有必要)",s):return 1
    if re.search(r'^(?:yesterday|the earlier plan|my classmate|last week|a note in|we previously|for reference|昨天|先前|我的同学|上周|旧练习册|我们之前|供参考)',s):return 2
    return 0
def simple(s):
    s=s.casefold()
    if re.search(r"^(?:do not|no need|i don't want|不要|无需|我不想)",s):return 1
    if re.search(r'^(?:yesterday|the earlier plan|my classmate|昨天|先前|我的同学)',s):return 2
    return 0
