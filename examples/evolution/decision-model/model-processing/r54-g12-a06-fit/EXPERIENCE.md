# G12-A06 attempt 01 — technical fit negative, model-processing experience

Scope: R5.4 Owner #1847/7509810406, dispatch #1857/7512003944. Not a terminal technical pass or business qualification. Source and actual fit receipt accompany this record. V100 host CPU only; no GPU lease consumed.

## E44 evidence and reusable method

- Inherit E43 exact 40-file capture and base SHA, and the actual pre-fit diagnostic. The isolated last-block FFN down route avoids unverified isolation of Gemma's tied embedding/output tensor.
- Full-vocabulary native forward reference: post-FFN RMS, layer scalar, final RMS, Q8_1 F32 activation rounding and final softcap. Full 262144 vocabulary x 18 positions RMS 2.34625e-6 versus captured logits. This is a reference forward, not exact native backward or CUDA dispatch.
- Eight analytical STE updates, rank 4, 76800 factors, 12 train/6 cal, 39.946s CPU, 5719.85 MiB RSS. Predicted delta RMS .000441439 < .001, unchanged train CE, no native reload. Base unchanged. The adapter is unqualified.
- Existing-capture signal diagnosis: 12/12 train and 6/6 cal targets already top1. Minimum train target probability .999970894, minimum train margin 10.90316. CE64 confirms saturation rather than only FP32 CE measurement loss. This supports insufficient usable supervision as a likely cause, not a factorial causal claim.
- Reusable rule: before fitting, audit target probability, margin, loss and gradient scale using training-only positions. A neutral smoke panel can validate template/forward parity but is not automatically suitable for nonzero training-effect verification. Keep calibration disjoint; do not tune against it. Use a separately pinned neutral technical panel with non-saturated, valid targets, then a scoped new admission if permitted by budget. Retain this negative and the unchanged native gates; do not simply increase LR, lower signal floor, or repeatedly fit saturated data. Technical supervision is not business data, and neither this fit nor a later technical pass establishes business benefit.
- Next: assess a bounded neutral train-only signal panel; no automatic second fit or GPU attempt. Native scale-zero and fitted reload with actual full-vocab delta/residual parity remain required after CPU gate. No model-family-wide no-go.

Durable path: ~/.cache/domain-harness/v01110/r54-g12-a06-fit/attempt-01.
Fit job job_01M9AEVVGE00RKTXKAAGMT0WNT EXIT1; readback job_01M9AEYY6T00T57TEP3Y79368B EXIT0; diagnostic job_01M9AF02XV00RK9DQG5T9TTCJQ EXIT0.
Fit receipt SHA256 75af8ab9d97d56141bc40db77a6fa5aac4fc0639bff17abbd918951dc74d9439; diagnostic SHA256 6f7a1fc4126870eefae9af39afb12b79462cab5c1facd855fe284a6ffe8150bf; log SHA256 ac44b687db6b64aa25b04b65b2a364813037ceca5004bd667bab76d1ad0727f0.
