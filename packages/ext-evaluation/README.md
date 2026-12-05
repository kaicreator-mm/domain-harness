# @kaicreator/dh-ext-evaluation

Deterministic classification metrics and group dataset splitting

classificationMetrics(pairs,labels,maxRows?): accuracy, confusion matrix, per-class and macro F1 (zero denominator=0). splitDataset(rows,seed,validationFraction,testFraction,maxRows?): deterministic group-preserving hash split; no exact ratio or class balancing. Labels and groups are Business-provided.
