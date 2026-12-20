# Prompt replay

Replays sampled chat requests against a running XoRL server, with the arrival pattern they had in production. Useful
for checking sequence-length mix, packing and sampling throughput on realistic traffic.

```bash
# tokenize and plan batches only, no server needed
python replay.py --config config.yaml --dry-run

# replay against a running server
python replay.py --config config.yaml
```

Settings live in `config.yaml`. The `source` block points at the Hugging Face dataset repo with the samples, one JSONL
file per model.
