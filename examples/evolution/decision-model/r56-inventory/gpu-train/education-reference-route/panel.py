"""Read-only contextual reference resolution; the two role-bound records are visible metadata."""
P=[
[
("Check the earlier topic rather than today's topic.","核查先前的主题，而不是今天的主题。"),
("Return to the item we covered before this lesson.","回到这节课之前学过的事项。"),
("I want to check the prerequisites for the previous subject.","我想核查前一个主题的先修条件。"),
("Review the exercise belonging to our last topic.","查看属于上一个主题的练习。"),
("Use the topic from the earlier lesson, please.","请使用早先课程的主题。"),
("Look at what we were studying before the current unit.","查看当前单元之前学的内容。"),
("Go back one lesson to check that topic.","回到上一课核查那个主题。"),
("Check the item we finished discussing before moving here.","核查转到这里前讨论完的事项。"),
("Instead of the present unit, inspect the preceding one.","不要检查当前单元，检查前一个单元。"),
("The subject immediately before this is the one I mean.","我指的是紧接在当前主题之前的主题。"),
("My request concerns the material we had moved on from.","我的请求涉及我们已经转离的学习材料。"),
("Check what came before the lesson now in progress.","核查正在进行的课之前的内容。"),
("I am referring back to the earlier of our two lesson records.","我指回两条课程记录中较早的那条。"),
("Revisit the one that was active before the change of topic.","重新查看切换主题前有效的那个。"),
("Not the unit we are on now; the one just prior to it.","不是现在所在的单元，而是紧接在它之前的。"),
("I want the check associated with our preceding learning item.","我要核查我们前一个学习事项。"),
("Check the topic left behind when we switched to this lesson.","核查切换到本课时留下的主题。"),
("My question is about the one we studied last, before the present item.","我的问题是关于当前事项之前上一次学的内容。"),
("Use the former lesson's record for this check.","本次核查使用前一课的记录。"),
("The record I need is from before we started this topic.","我要的记录来自开始这个主题之前。")
],
[
("Check the topic we are studying now.","核查我们正在学的主题。"),
("Stay with today's lesson and check its prerequisites.","继续今天的课并核查其先修条件。"),
("Review the exercise for the current subject.","查看当前主题的练习。"),
("Use the active topic, not the earlier one.","使用当前有效主题，而不是早先的主题。"),
("I want the check for our present unit.","我要核查我们目前的单元。"),
("Keep going with the item under discussion.","继续目前讨论的事项。"),
("Check the subject we have just switched to.","核查我们刚切换到的主题。"),
("The lesson in progress is the one I mean.","我指的是正在进行的课。"),
("Do not go back; inspect the material in the active lesson.","不要返回，检查当前课的材料。"),
("My question refers to the subject we are on at the moment.","我的问题指我们此刻所在的主题。"),
("Use the learning record that is presently active.","使用目前有效的学习记录。"),
("Check the one we moved to after the earlier subject.","核查在较早主题之后转到的那个。"),
("I am referring to the ongoing item rather than the one we left.","我指正在进行的事项，而非已经离开的事项。"),
("The newer of these lesson records is the one to examine.","要检查的是这两条课程记录中较新的那条。"),
("Remain on the topic currently being considered.","保持在目前正在考虑的主题。"),
("Check what we are working through at this point.","核查我们目前正在学习的内容。"),
("I mean the unit active since we changed the topic.","我指切换主题以来有效的单元。"),
("The latest learning item is the target of my question.","最新学习事项是我的问题对象。"),
("Use the record for the lesson underway, not its predecessor.","使用正在进行的课的记录，而非其前一课。"),
("My requested check concerns our immediate learning activity.","我请求的核查涉及眼前的学习活动。")
],
[
("Please check one of those topics, but I haven't chosen which.","请核查其中一个主题，但我还没选哪个。"),
("Could you check that lesson? I can't tell which record I mean.","能核查那节课吗？我说不清指哪条记录。"),
("I am not sure whether to review the old or current topic.","我不确定要查看旧主题还是当前主题。"),
("I need a check but have not specified the learning item.","我需要核查，但尚未指定学习事项。"),
("Maybe we should review something from either lesson.","也许应该查看两节课中的一些内容。"),
("Check it, though I have not said which topic.","核查一下，尽管我没说哪个主题。"),
("I haven't decided which of the two lessons to inspect.","我尚未决定检查两节课中的哪节。"),
("The intended topic is not yet clear to me.","我还不清楚想核查的主题。"),
("I want a check on a lesson, without identifying it.","我想核查一节课，但没有指出是哪节。"),
("Either record could be what I meant; let me decide later.","两条记录都可能是我指的，之后再决定。"),
("My request has no indication of which lesson it concerns.","我的请求没有表明涉及哪节课。"),
("Before checking anything I need to settle on one of the topics.","核查前我需要先确定一个主题。"),
("The choice between these two learning items is still open.","这两个学习事项之间的选择仍未确定。"),
("I cannot identify the intended lesson from my own request yet.","目前我自己也无法根据请求识别想要的课。"),
("There is a topic to check, but I have supplied no reference to it.","有个主题要核查，但我没提供其指代。"),
("I might mean either the former or the active record.","我可能指前一条记录，也可能指当前记录。"),
("Help with whichever lesson I eventually specify.","帮助核查我最终指定的那节课。"),
("I have not resolved which learning record this question is about.","我尚未确定此问题涉及哪条学习记录。"),
("The target is still undecided; I have only asked for a review.","目标仍未决定，我只请求了查看。"),
("I cannot choose the relevant one of the two records yet.","我暂时无法选出两条记录中相关的那条。")
]]
def rows(split):
 a,b={'fit':(0,8),'cal':(8,12),'dev':(12,16),'transfer':(16,20)}[split]
 return [dict(text=q[l],label=k,lang=l,family=f'{k}-{j}') for k,ps in enumerate(P) for j,q in enumerate(ps[a:b],a) for l in (0,1)]
def anchors():return [dict(text=t,label=k) for k,t in enumerate(('earlier learning topic','current learning topic','unresolved topic reference'))]
def metric(rr,p):
 # Scenarios: both role bindings present, requested binding absent, and order reversed.
 out=[];wrong=0;exact=0;known=0
 for r,y in zip(rr,p):
  k=r['label'];known+=int(k<2 and y==k)
  for types in ([0,1,2],[1,0,2],[1-k,2] if k<2 else [0,2]):
   e=k if k in types else 2;v=y if y in types else 2
   exact+=int(v==e);wrong+=int(v!=2 and v!=e)
 return dict(rows=len(rr)*3,exact=exact,falseSpecific=wrong,knownRecall=known,knownCount=sum(r['label']<2 for r in rr),conceptExact=sum(r['label']==y for r,y in zip(rr,p)),classCorrect=[sum(r['label']==y==k for r,y in zip(rr,p)) for k in range(3)])
