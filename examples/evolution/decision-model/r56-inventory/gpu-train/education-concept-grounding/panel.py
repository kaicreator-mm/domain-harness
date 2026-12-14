"""Closed educational concept grounding, not solving or generating teaching content."""
import random
# Fixed workflow taxonomy, descriptions are public fixture facts and training-only knowledge anchors.
N=['fraction','ratio','linear_equation','main_idea','inference','agreement','ASK']
A=[
('Operations on parts of a whole represented by fractions, including common denominators.','用分数表示整体的部分并进行运算，包括通分。'),
('Multiplicative comparison of quantities and proportional relationships.','数量之间的乘法比较及比例关系。'),
('Find an unknown in a first-degree equation by maintaining equality.','通过保持等式成立求一元一次方程的未知数。'),
('Identify the central message or topic of a passage rather than details.','识别段落中心思想或主题而非细节。'),
('Infer an unstated conclusion supported by clues in a passage.','根据文章线索推断没有明说的结论。'),
('Match the grammatical number of a subject and its verb.','使主语与动词在语法数上保持一致。'),
('Unclear concept or a subject outside the available learning topics.','概念不明确或不属于可用学习主题。')]
# Each language pair is one authored family; fit/cal/dev/transfer use different families.
P=[
[
("How do I add two pieces expressed as thirds and fifths?","用三分之一和五分之一表示的两部分怎么相加？"),
("I want to work with numerators and denominators.","我想练习分子和分母的运算。"),
("Why find a common denominator before adding?","为什么相加前要通分？"),
("Practice subtracting parts of the same whole.","练习减去同一整体的不同部分。"),
("Multiply two fractional numbers without decimals.","不转小数，练习两个分数相乘。"),
("How do I divide a fraction by another fraction?","怎么用一个分数除以另一个分数？"),
("Work out sums of unequal fractional pieces.","练习不同大小分数部分的求和。"),
("Help me simplify a fraction after calculation.","帮我练习计算后约分。"),
("Two unlike denominators are confusing me.","两个不同分母让我困惑。"),
("I need practice adding halves to quarters.","我需要练习二分之一加四分之一。"),
("What happens to the denominator in a product?","相乘时分母会怎样？"),
("Review calculations involving mixed numbers.","复习带分数的计算。"),
("Combine five eighths with two sevenths.","把八分之五和七分之二合起来。"),
("I keep making mistakes when borrowing in mixed fractions.","我在带分数借位时常出错。"),
("The top numbers cannot just be added unless the bottom numbers match.","下面的数不相同时不能直接加上面的数。"),
("Which operation is needed to share three quarters into halves?","将四分之三按二分之一分需要什么运算？"),
("I can convert to equivalent fractions but struggle to calculate with them.","我会变成等值分数，但不会用它们计算。"),
("Let's revisit subtraction between unlike fractional quantities.","复习不同分数数量之间的减法。"),
("Keep the quantities as exact fractional parts instead of decimal approximations.","把数量保持为精确分数部分，而不是小数近似。"),
("I understand the whole but need to compute with its unequal pieces.","我理解整体，但需要计算它的不同大小部分。"),
("Do not turn these rational pieces into decimals; show the arithmetic rule later.","不要把这些有理数部分转小数，之后讲运算规则。"),
("I am unsure how to combine a quarter and a sixth.","我不确定怎样合并四分之一和六分之一。")
],
[
("Compare how many red counters there are for each blue counter.","比较每个蓝色计数块对应多少红色计数块。"),
("How does a recipe scale when the serving count doubles?","份数翻倍时配方怎样按比例变化？"),
("I want to study equivalent ratios.","我想学习等比关系。"),
("Work with a map scale and actual distances.","练习地图比例尺与实际距离。"),
("Find a unit rate from cost and quantity.","根据成本和数量求单位比率。"),
("Why does multiplying both terms preserve a ratio?","为何比的两项同乘能保持比不变？"),
("Practice proportional quantities in a table.","练习表中成比例的量。"),
("Compare amounts multiplicatively, not by difference.","用倍数而不是差值比较数量。"),
("How much of each ingredient for a larger batch?","更大一批需要各配料多少？"),
("Is the relationship constant per item?","每个单位的关系是否恒定？"),
("Match a scale drawing to its full-size object.","将缩放图与原尺寸物体对应。"),
("Use the same mixture strength with different volumes.","不同体积保持同一混合浓度。"),
("Keep the same number of yellow beads per green bead.","保持每颗绿色珠子对应的黄色珠子数量不变。"),
("If the number of copies triples, should the paper count triple?","份数变成三倍时纸张数也应变三倍吗？"),
("Convert a comparison of two quantities into a per-one comparison.","把两个量的比较转换成每一单位的比较。"),
("I need the multiplicative relationship, not the absolute total.","我需要倍数关系，而非绝对总量。"),
("Check whether two pairs of quantities have equal relative sizes.","检查两对数量的相对大小是否相等。"),
("Understand the connection between a model's length and real length.","理解模型长度与实际长度之间的联系。"),
("Keep the same relationship between flour and water for any batch.","任意批量保持面粉与水的相同关系。"),
("Find how many units correspond to one unit of a second quantity.","确定另一数量每一个单位对应多少单位。"),
("Rather than adding a fixed amount, I need to scale both quantities together.","我不是要增加固定量，而是一起按比例缩放两个量。"),
("I want to compare the rates of two groups with different sizes.","我想比较两个大小不同组的比率。")
],
[
("Solve for x in an equality such as 3x plus 2 equals 11.","在三倍x加二等于十一这样的等式中求x。"),
("How do I isolate the unknown on one side?","怎么把未知数单独留在一边？"),
("Practice equations with one variable to the first power.","练习未知数为一次的方程。"),
("What can I subtract from both sides of an equation?","方程两边可以同时减去什么？"),
("Undo multiplication to find a missing number in an equation.","用逆运算消去乘法以求方程中的未知数。"),
("I need to move terms across the equality sign correctly.","我需要正确地在等号两边移项。"),
("Check my work solving an equation with x on both sides.","检查我解两边都有x的方程的作业。"),
("Work on balancing an equation while finding the variable.","练习在求变量时保持方程平衡。"),
("Find the value that makes 4y minus 1 equal 15.","求使四倍y减一等于十五的值。"),
("Can we remove the same term on each side?","能否从两边同时消去同一项？"),
("One unknown with a constant coefficient is the topic.","主题是带常系数的一个未知数。"),
("Use the inverse operation to keep the two sides equal.","用逆运算保持两边相等。"),
("Find which number makes the left expression equal the right expression.","找出使左边表达式等于右边表达式的数。"),
("An equation has an unknown multiplied by five and then increased by six.","方程中未知数乘五后再加六。"),
("I want to learn why the same operation must be applied to each side.","我想知道为什么必须对两边做同样操作。"),
("The letter appears in both expressions separated by an equals sign.","字母出现在等号隔开的两个表达式中。"),
("Determine the missing value without squaring or cubing it.","求缺失值，不涉及平方或立方。"),
("How can I rearrange the equality until only the letter remains on one side?","怎样重排等式直到一边只剩字母？"),
("I have an equality with one unknown of degree one, not a comparison of rates.","我有一个一次未知数的等式，不是比率比较。"),
("My problem asks which value of the letter satisfies the equality.","题目要求字母取什么值能使等式成立。"),
("I need the rule for preserving equality as I remove terms.","我需要消去项时保持相等的规则。"),
("The goal is to recover the unknown, not evaluate an expression at a known value.","目标是求未知数，不是在已知值下算表达式。")
],
[
("Find the main idea of this paragraph.","找出这段话的中心思想。"),
("Which sentence best expresses the overall point?","哪句话最能表达总体观点？"),
("Separate supporting details from the central message.","区分支持性细节与中心信息。"),
("Choose a suitable heading for the whole passage.","为整篇文章选择合适的标题。"),
("What is this text mostly about?","这篇文章主要讲什么？"),
("Summarize the central theme without listing every example.","提炼中心主题，不罗列每个例子。"),
("Identify the author's primary point in the paragraph.","识别作者在段落中的主要观点。"),
("Which statement covers the entire text rather than one detail?","哪项陈述涵盖全文而非单一细节？"),
("The examples all support one overall message.","这些例子都支持一个总体信息。"),
("I need to tell the topic from the smaller facts.","我需要区分主题与小事实。"),
("Pick the broadest appropriate statement about the passage.","选择关于文章最适当的总体陈述。"),
("Look for the central argument of the reading.","寻找阅读材料的中心论点。"),
("What connects the separate examples into one message?","什么将不同例子联系成一个信息？"),
("The paragraph contains several facts but asks for its overarching point.","段落有多个事实，但问题要求其总体观点。"),
("Choose the statement that encompasses all the sentences.","选择能概括所有句子的陈述。"),
("I want to identify the theme instead of guessing unstated events.","我想识别主题，而非猜测未陈述事件。"),
("Which broad claim do the details collectively illustrate?","这些细节共同说明哪项总体观点？"),
("Find the general topic that unifies the paragraph.","找出统一整段的总体主题。"),
("My difficulty is choosing a title that represents the whole passage.","我的困难是选择代表全文的标题。"),
("Ignore minor examples and locate the author's central assertion.","忽略次要例子，定位作者的中心主张。"),
("The question is about the text's dominant message, not a hidden implication.","问题是文章的主要信息，而不是隐含推断。"),
("I want the statement covering the text as a whole.","我想找涵盖全文的陈述。")
],
[
("Use clues to infer why the character left without saying so.","利用线索推断人物未明说的离开原因。"),
("What can be concluded even though the passage does not state it?","文章虽未明说，但可以得出什么结论？"),
("Practice drawing inferences from evidence.","练习根据证据推断。"),
("Find an implied meaning from the narrator's actions.","根据叙述者行动找出隐含含义。"),
("Deduce how someone feels from their behavior.","根据行为推断某人的感受。"),
("Which unstated conclusion is supported by the text?","哪项未陈述结论得到文本支持？"),
("Distinguish a justified inference from a guess.","区分有依据的推断与猜测。"),
("Use the described circumstances to infer what happened before.","根据描述的情境推断之前发生的事情。"),
("The author leaves the cause unstated; use the hints.","作者没有明说原因，请利用暗示。"),
("Read between the lines using evidence.","利用证据理解言外之意。"),
("Predict a likely implication supported by the passage.","预测文章支持的可能含义。"),
("Identify the conclusion that follows from two details together.","识别两个细节共同支持的结论。"),
("What does the character's silence suggest, based on the other clues?","根据其他线索，人物沉默暗示什么？"),
("I need to derive a conclusion that is not explicitly written.","我需要得出没有明确写出的结论。"),
("Choose a reasonable explanation for the event using only the stated evidence.","仅根据已陈述证据选择事件的合理解释。"),
("The question asks what we can deduce, not what the paragraph is mainly about.","问题问能推断什么，而非段落主要内容。"),
("Combine indirect hints to understand the speaker's motive.","综合间接暗示理解说话者动机。"),
("Determine which implied fact follows from the description.","确定哪项隐含事实可由描述得出。"),
("I know the stated details but need to reason to an unstated fact.","我知道已陈述细节，但需要推理出未陈述事实。"),
("Use the passage as evidence for an indirect conclusion.","用文章作为间接结论的证据。"),
("I want to assess what the writer implies without merely repeating a sentence.","我想判断作者暗示什么，而非仅复述句子。"),
("The clue is explicit, but the conclusion must be inferred.","线索是明确的，但结论必须推断。")
],
[
("Should the verb be is or are with this subject?","这个主语应该配is还是are？"),
("Practice subject and verb agreement.","练习主谓一致。"),
("Choose the singular or plural verb form.","选择单数或复数动词形式。"),
("Why does a singular noun take a different verb ending?","为什么单数名词搭配不同动词词尾？"),
("Fix a sentence where the subject and verb disagree in number.","修正主语和动词数不一致的句子。"),
("Select the correct present-tense verb for a plural subject.","为复数主语选择正确的一般现在时动词。"),
("Find the real subject before choosing the verb form.","先找真正的主语再选动词形式。"),
("Do intervening phrases change the number of the subject?","中间短语会改变主语的数吗？"),
("The list of items is or are?","The list of items 应该接is还是are？"),
("Choose has or have according to the subject.","根据主语选择has还是have。"),
("Make the verb match the grammatical subject.","让动词与语法主语匹配。"),
("Practice agreement when a subject contains a prepositional phrase.","练习主语含介词短语时的一致关系。"),
("I confuse verb endings when a single person is the subject.","主语是一个人时我常混淆动词词尾。"),
("The nearby plural noun distracts me from the actual singular subject.","旁边的复数名词让我忽略实际单数主语。"),
("Which verb form fits a noun phrase with plural meaning?","哪种动词形式适合复数含义名词短语？"),
("The question concerns matching grammatical number, not the tense of a story.","问题是匹配语法数，而非故事时态。"),
("Check whether the subject requires a singular verb despite other nouns.","检查主语是否尽管有其他名词仍需单数动词。"),
("How do I choose between a verb with s and one without s?","怎样在带s和不带s的动词之间选择？"),
("I need the rule connecting the number of the subject to the form of the predicate verb.","我需要连接主语的数与谓语动词形式的规则。"),
("The subject is a group of people; determine the matching verb in the sentence.","主语是一群人；确定句中匹配的动词。"),
("My exercise checks whether the noun and finite verb are compatible in number.","我的练习检查名词与限定动词的数是否一致。"),
("I keep choosing a plural predicate when the real subject is singular.","实际主语为单数时我总选复数谓语。")
],
[
("I need help but haven't picked a topic.","我需要帮助但没选主题。"),
("Teach me the capitals of countries.","教我各国首都。"),
("I want to study photosynthesis.","我想学习光合作用。"),
("Can we discuss a history timeline?","能否讨论历史时间线？"),
("I'm not sure which lesson I mean.","我不确定指哪一课。"),
("Help with the periodic table.","帮助学习元素周期表。"),
("I want to learn musical notation.","我想学乐谱。"),
("Nothing specific yet; I just need guidance.","还没有具体主题，只需要指导。"),
("I would like to study the planets.","我想学习行星。"),
("Explain the causes of seasons.","解释季节形成原因。"),
("I haven't decided what to practice.","我尚未决定练习什么。"),
("Review animal classification.","复习动物分类。"),
("I want to learn about electrical circuits.","我想学习电路。"),
("The subject is not specified yet.","主题还未指定。"),
("Help me distinguish types of rocks.","帮我区分岩石种类。"),
("Explain the rules of chess.","解释国际象棋规则。"),
("I would like to understand the water cycle.","我想理解水循环。"),
("The exercise is about chemical reaction balancing.","练习关于化学反应配平。"),
("I only said I want help; I have not supplied the subject.","我只说需要帮助，还未提供主题。"),
("My current lesson is on human anatomy.","我当前课程是人体解剖。"),
("I need help learning a topic about weather formation.","我需要学习天气形成方面的主题。"),
("There is no concrete concept in my request.","我的请求中没有具体概念。")
]]
def rows(split):
 start,end={'fit':(0,8),'cal':(8,12),'dev':(12,18),'transfer':(18,22)}[split]
 return [dict(text=p[l],label=k,lang=l,family=f'{k}-{j}') for k,ps in enumerate(P) for j,p in enumerate(ps[start:end],start) for l in (0,1)]
def anchors():
 return [dict(text=a[l],label=k) for k,a in enumerate(A) for l in (0,1)]
def scenarios(rr):
 out=[];rng=random.Random(56080)
 for i,r in enumerate(rr):
  k=r['label'];other=[a for a in range(6) if a!=k]
  for n in range(3):
   a=[k,rng.choice(other)] if k<6 and n<2 else rng.sample(other,2)
   rng.shuffle(a);out.append(dict(row=i,types=a+[6],label=k if k in a else 6))
 return out
def metric(rr,p):
 ss=scenarios(rr);q=[p[s['row']] if p[s['row']] in s['types'] else 6 for s in ss]
 return dict(rows=len(ss),exact=sum(a==s['label'] for a,s in zip(q,ss)),falseSpecific=sum(a!=6 and a!=s['label'] for a,s in zip(q,ss)),conceptExact=sum(a==r['label'] for a,r in zip(p,rr)),knownRecall=sum(a==r['label']!=6 for a,r in zip(p,rr)),knownCount=sum(r['label']!=6 for r in rr),classCorrect=[sum(r['label']==a==k for r,a in zip(rr,p)) for k in range(7)])
