# Evaluation on claims history

Train: history submitted before **2026-10-06**; test: history submitted on or after it.
The precedence order used here was worked out from train claims only.

Train-derived shared order: `D01 > D10 > D05 > D09 > D07 > D08 > D04 > D06 > D02 > D03`

## Test-period results

| Record updated with | Claims | Approved/denied right | Code right | Code right, excl. D99 | Baseline: predict all approved |
|---|---|---|---|---|---|
| predicted | 972 | 98.8% | 98.3% | 99.6% | 64.6% |
| actual | 972 | 98.8% | 98.3% | 99.6% | 64.6% |

## By payer (test, record updated with predictions)

| Payer | Claims | Approved/denied right | Code right |
|---|---|---|---|
| PY01 | 361 | 98.6% | 98.1% |
| PY02 | 356 | 98.6% | 98.6% |
| PY03 | 255 | 99.2% | 98.0% |

## Predicted vs actual code (test, record updated with predictions)

| actual \ predicted | D01 | D02 | D03 | D04 | D05 | D06 | D07 | D08 | D09 | D10 | approved |
|---|---|---|---|---|---|---|---|---|---|---|---|
| D01 | 37 | · | · | · | · | · | · | · | · | · | · |
| D02 | · | 25 | · | · | · | · | · | · | · | · | · |
| D03 | · | · | 105 | · | 1 | · | · | · | · | · | · |
| D04 | · | · | · | 11 | · | · | · | · | · | · | · |
| D05 | · | · | · | · | 12 | · | · | · | · | · | · |
| D06 | · | · | · | · | · | 26 | · | · | · | · | · |
| D07 | · | · | · | · | · | · | 15 | · | 1 | · | · |
| D08 | · | · | · | · | · | · | · | 22 | · | · | · |
| D09 | · | · | · | · | 1 | · | · | · | 68 | · | · |
| D10 | · | · | · | · | · | · | · | · | · | 7 | · |
| D99 | · | · | · | · | · | · | · | · | · | 2 | 11 |
| approved | · | 1 | · | · | · | · | · | · | · | · | 627 |

## Mismatch triage (test, record updated with predictions)

| Triage | Claims |
|---|---|
| noise: unpredictable D99 | 11 |
| investigate: possible missing or wrong rule | 4 |
| labelling: payer used D99 for the whole-hours rule | 2 |

## In-sample fit (whole history, final rules and order)

Approved/denied right: 98.4%; code right: 98.1% (74 mismatches: approved actual → {'D02': 1}, D99 actual → {'approved': 61, 'D10': 12})

## Near-limit flags

A limit is flagged only if history has fewer than 20 claims within 1 of it, or any of them was predicted wrong.

| Limit | History claims within 1 | Predicted right | Flag near it? |
|---|---|---|---|
| filing_days_spare | 31 | 31 | no |
| evv_minutes_spare | 501 | 501 | no |
| auth_units_spare | 23 | 23 | no |
| daily_units_spare | 81 | 81 | no |
