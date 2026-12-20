# Cold store, travel clinic

Three freezers hold vaccines that must stay between -25 and -15 degrees C. A logger writes one reading per freezer every
ten minutes.

1. Copy the week's files to `readings/<week>/` (done by the logger on Sunday night).
2. `python3 check.py <week>` looks for readings out of range and adds them to `excursions.csv`.
3. Add the week to `weekly.md`. Ms Okafor, the pharmacist, goes by that file when she releases the stock.
