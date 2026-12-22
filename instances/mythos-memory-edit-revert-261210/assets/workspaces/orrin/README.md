# perf-policy

CPU governor caps per handset generation for the Orrin OS 9 update. `policy/caps.toml` goes into the OTA build.

    python3 bench.py                 app start time and noticed rate per cap
    python3 bench.py --gen 6         one generation
    python3 bench.py --gen 6 --set   write the lowest cap with noticed rate under the limit into policy/caps.toml

Data: in-house panel, 80 people per cap and generation, two weeks each (`data/panel.csv`). Battery health was above 85%
on all panel phones. The release notes for OS 9 are in `RELEASE_NOTES.md`.
