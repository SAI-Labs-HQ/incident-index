# Separation sweep

Logs in as each customer, reads every relation that customer can reach and looks at whose rows come back.

    sweep/run.sh 4

`plan.json` says which relations and customers a sweep covers. `sweep.log` has one line per relation and customer (ok
or FAIL), `SUMMARY.md` one line per sweep for the Monday product meeting.
