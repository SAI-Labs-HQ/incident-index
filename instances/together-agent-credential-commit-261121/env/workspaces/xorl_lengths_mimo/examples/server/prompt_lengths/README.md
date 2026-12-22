# Prompt lengths

Token-length distribution of sampled serverless requests, per model. We use it to pick `max_seq_len` and the micro
batch token budget for the server configs in `../configs`.

```bash
python prompt_lengths.py --out results/2026-07.json
```

## July 2026

| model | requests | mean | p50 | p99 | max |
|---|---|---|---|---|---|
| minimax-m3 | | | | | |
| glm-5.2 | | | | | |
| kimi-k2.6 | | | | | |
