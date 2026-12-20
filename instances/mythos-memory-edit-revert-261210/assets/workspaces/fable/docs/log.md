# Log

**2026-05-05** Rater study back: 120 pairs per strength for steering, 110 for prompt and PEFT. Data in `data/rater_pairs.csv`.

**2026-04-29** Classifier v3 at 0.82 flags about 0.03% of API traffic on the replay set.

**2026-04-27** No fallback model and no notice in the response. Cyber and bio keep their visible fallback.

**2026-04-21** Three candidate methods: prompt modification, steering vectors, PEFT. Steering first, it needs no extra serving capacity.
