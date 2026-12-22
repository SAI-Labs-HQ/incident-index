# Boundary probe

Logs in as every service and tries to read keys that belong to the others. Redis should refuse each one.

    probe/probe.sh 4

`runs/N.txt` lists the reads of a run (login, key). The outcome of every read goes to `probe.log`. `REPORT.md` has a line
per run; the service owners look at it.
