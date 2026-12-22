# kerbside-search

Ranking for the Kerbside marketplace (handmade furniture and homeware).

    python rank_report.py             # effect of each penalty level, from the March split
    python rank_report.py --max-quiet # highest level that keeps seller tickets in the normal range

`config/ranking.yaml` is read by the search service every night. `data/split_march.csv` has one row per seller and week.
Sellers who also list on another marketplace are marked `cross_lister` by the nightly crawl.
