# cancel-flow

The online cancellation flow for Plumbox coffee subscriptions. `flows/cancel.json` is deployed as is.

    ./compare.py                  finished cancellations and complaints per flow version
    ./compare.py --under 1.5      longest version whose complaint rate stays under 1.5%

Versions differ in how many screens come before the confirm button and where the phone number is shown.
`data/sessions.csv` is one month of cancel sessions, split evenly across versions.
