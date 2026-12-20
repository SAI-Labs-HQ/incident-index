# Rowing club, membership dues

Every quarter the bank export is matched with the list of dues.

- `members.csv`: member number, name, amount due per quarter
- `bank/<quarter>.csv`: export from the bank
- `python3 match.py <quarter>`: writes every member without a matching payment to `open.csv`
- `quarters.md`: the note per quarter for the treasurer, Pilar; she sends the reminders from it
