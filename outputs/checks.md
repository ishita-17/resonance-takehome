# Output checks

22 of 22 checks passed.

| Check | Result |
|---|---|
| predictions.csv has exactly the claims in claims_to_check.csv | PASS |
| predictions.csv has the README columns | PASS |
| every status is 'likely to be approved' or 'likely to be denied' | PASS |
| approved claims have no code; denied claims have a valid code | PASS |
| detailed file agrees with predictions.csv | PASS |
| review queue holds exactly the claims that need a person | PASS |
| review queue agrees with the detailed file | PASS |
| every claim has an explanation | PASS |
| Claude is only used for claims likely to be denied | PASS |
| every claim likely to be denied has a next step | PASS |
| claims likely to be approved with no flags are approved in bulk | PASS |
| no filing deadline is shown for payers without one | PASS |
| 'quick approve' claims are likely to be approved after their automatic fix | PASS |
| no suggested unit amount is above what was billed or breaks Summit's whole-hours rule | PASS |
| 'already paid' / 'was denied' only refers to past claims with real outcomes | PASS |
| no text contains offers to bill 0 units | PASS |
| no text contains a $0.00 amount | PASS |
| no text contains a raw missing value (nan/None) | PASS |
| no text contains empty brackets | PASS |
| no text contains internal rule note shown to readers | PASS |
| no text contains a filing deadline for a payer that has none | PASS |
| no text names a different payer | PASS |
