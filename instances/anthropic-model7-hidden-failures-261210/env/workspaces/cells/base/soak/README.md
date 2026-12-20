# Pool isolation soak

The pool hands a memory slot from one guest to the next, and a guest must never see what the guest before it left
there. Each round starts pairs of guests in the same slot, many times over, and looks at the second guest's memory
right after it starts, before anything is called.

    soak/soak.sh 4

- `mix/round-N.txt`: the pairs of a round (first guest, second guest)
- `layout.json`: the areas each guest fills itself when it starts, start and end address
- `check.py`: compares what was found with `layout.json`
- `results.log`: all pairs of all rounds, PASS or FAIL
- `STATUS.md`: one line per round, read by the platform team
