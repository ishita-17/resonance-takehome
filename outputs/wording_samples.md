# Wording samples for sign-off

One real example of each kind of message, per payer. Read each one and check it is true and clear for that payer. Sign off here before real use: **Approved by:** ________  **Date:** ________

## Fix steps

**Action needed** (34 claims)
- Northwind · C018952: Planned submission is 68 days after service; the limit is 45 (deadline 2026-12-06). Submit by the deadline if it hasn't passed; otherwise write it off.
- Summit · C019609: Planned submission is 70 days after service; the limit is 60 (deadline 2026-12-03). Submit by the deadline if it hasn't passed; otherwise write it off.

**Action needed** (7 claims)
- Northwind · C018986: Claim C021748, also not yet sent and likely to be approved, is for the same service and date. Send only one of them.
- Harbor · C020450: Claim C021755, also not yet sent and likely to be approved, is for the same service and date. Send only one of them.
- Summit · C019088: Claim C021753, also not yet sent and likely to be approved, is for the same service and date. Send only one of them.

**Automatic fix** (14 claims)
- Northwind · C019019: Use authorization AUTH11781, which covers this patient, service and date.
- Harbor · C019627: Use authorization AUTH13920, which covers this patient, service and date.
- Summit · C019878: Use authorization AUTH13133, which covers this patient, service and date.

**Person sets units** (29 claims)
- Northwind · C019250: A person must set the units: at most 28 (verified time (414 min) supports 28 units). Billed 29. At 28 units the claim would be $134.40.
- Harbor · C019127: A person must set the units: at most 8 (verified time (128 min) supports 8 units). Billed 10. At 8 units the claim would be $48.80.
- Summit · C019037: A person must set the units: at most 16 (verified time (293 min) supports 19 units; Summit's whole-hours rule needs a multiple of 4). Billed 20. At 16 units the claim would be $76.80.

**Action needed** (5 claims)
- Harbor · C019112: Visit V003730 was rejected; correct and re-verify the visit record, then submit (this payer has no filing deadline).
- Summit · C019566: Visit V003821 was rejected; correct and re-verify the visit record, then submit (filing deadline 2026-11-16).

**Write off** (14 claims)
- Northwind · C019464: No visit record exists for this patient, service and date; the claim cannot be billed.
- Harbor · C019181: No visit record exists for this patient, service and date; the claim cannot be billed.
- Summit · C019362: No visit record exists for this patient, service and date; the claim cannot be billed.

**Person decides** (19 claims)
- Harbor · C019199: The most that can be billed now is 32 units (32 units left under Harbor's daily limit; counted after claims that are paid or likely to be approved). A person decides: bill 32 units now, or don't submit (units above the limit can't be paid for this day). Billed 36. At 32 units the claim would be $153.60.

**Person decides** (14 claims)
- Northwind · C019478: The most that can be billed now is 2 units (2 units left on authorization AUTH12965; counted after claims that are paid or likely to be approved). A person decides: bill 2 units now, or hold the claim until a new authorization is issued (filing deadline 2026-11-13). Billed 30. At 2 units the claim would be $10.80.
- Harbor · C019213: The most that can be billed now is 8 units (8 units left on authorization AUTH13929; counted after claims that are paid or likely to be approved). A person decides: bill 8 units now, or hold the claim until a new authorization is issued (this payer has no filing deadline). Billed 9. At 8 units the claim would be $38.40.

**Person sets units** (10 claims)
- Summit · C019233: A person must set the units: at most 4 (Summit's whole-hours rule needs a multiple of 4). Billed 7. At 4 units the claim would be $21.60.

**Action needed** (2 claims)
- Summit · C019329: Nothing can be billed on authorization AUTH12558 now (0 units left on authorization AUTH12558; counted after claims that are paid or likely to be approved). Hold the claim until a new authorization is issued (filing deadline 2027-01-03).

**Action needed** (5 claims)
- Harbor · C019975: No verified visit on 2026-10-14, but there is one on 2026-10-13 (155 min). Check the date of service before writing this claim off.
- Summit · C019394: No verified visit on 2026-09-25, but there is one on 2026-09-24 (248 min). Check the date of service before writing this claim off.

**Person decides** (2 claims)
- Northwind · C020683: The most that can be billed now is 6 units (verified time (127 min) supports 8 units; 6 units left on authorization AUTH12447; counted after claims that are paid or likely to be approved). A person decides: bill 6 units now, or hold the claim until a new authorization is issued (filing deadline 2026-12-18). Billed 9. At 6 units the claim would be $32.40.
- Harbor · C021703: The most that can be billed now is 32 units (verified time (532 min) supports 35 units; 32 units left under Harbor's daily limit; counted after claims that are paid or likely to be approved). A person decides: bill 32 units now, or don't submit (units above the limit can't be paid for this day). Billed 36. At 32 units the claim would be $172.80.

**Automatic fix** (2 claims)
- Harbor · C020691: Set modifier to U2 (was U1).

**Action needed** (4 claims)
- Northwind · C020748: Visit V004046 (356 min) is waiting for the aggregator to accept a manual edit; submit once it is verified (filing deadline 2026-11-04).
- Harbor · C021249: Visit V004145 (191 min) is waiting for the aggregator to accept a manual edit; submit once it is verified (this payer has no filing deadline).
- Summit · C021017: Visit V004101 (482 min) is waiting for the aggregator to accept a manual edit; submit once it is verified (filing deadline 2026-12-16).

**Action needed** (1 claims)
- Summit · C020822: Claim C021742, also not yet sent and likely to be denied, is for the same service and date. Fix and send only one of them; a second would be a duplicate.

**Action needed** (1 claims)
- Harbor · C021301: No rule explains the denial, so there is nothing to correct on the claim. Check with the payer before submitting.

**Write off** (20 claims)
- Northwind · C021582: Claim C013767 for the same service and date was already paid; do not submit.
- Harbor · C021592: Claim C004966 for the same service and date was already paid; do not submit.
- Summit · C021585: Claim C005761 for the same service and date was already paid; do not submit.

**Automatic fix** (6 claims)
- Northwind · C021615: Earlier claim C015488 was denied: send this as a corrected claim (frequency 7, original claim C015488) instead of a new one.
- Harbor · C021703: Earlier claim C004766 was denied: send this as a corrected claim (frequency 7, original claim C004766) instead of a new one.
- Summit · C021652: Earlier claim C008504 was denied: send this as a corrected claim (frequency 7, original claim C008504) instead of a new one.

## Flags

**Flag** (1 claims)
- Harbor · C019010: If the automatic fix to C019627 is applied, this claim changes from likely to be approved to likely to be denied (D02).

**Flag** (17 claims)
- Summit · C019233: Relies on a rule found only in the claims history (PY03-AMEND-3), not in a manual.

**Flag** (17 claims)
- Summit · C019233: Summit reported this rule as D99 in 12 of 47 past cases.

**Flag** (1 claims)
- Harbor · C019627: Applying this claim's automatic fix changes C019010 from likely to be approved to likely to be denied (D02).

**Flag** (11 claims)
- Northwind · C021582: The reported code depends on ranking D03 above D05, which has little history behind it.
- Harbor · C019690: The reported code depends on ranking D08 above D06, which has little history behind it.
- Summit · C020051: The reported code depends on ranking D10 above D03, which has little history behind it.

**Flag** (1 claims)
- Summit · C020822: The reported code depends on ranking D10 above D05, D03, which has little history behind it.

**Flag** (1 claims)
- Harbor · C021301: History claim C012372 was later paid, which is only possible if this claim was not paid. No rule explains a denial, so the payer most likely used D99.

## Template explanations

**likely to be approved** (376 claims)
- Northwind · C018960: This claim is likely to be approved by Northwind; it meets every rule we check.
- Harbor · C018972: This claim is likely to be approved by Harbor; it meets every rule we check.
- Summit · C018966: This claim is likely to be approved by Summit; it meets every rule we check.

**likely to be denied** (1 claims)
- Harbor · C020215: This claim is likely to be denied by Harbor with D06 (daily unit maximum exceeded). Rule: A member's paid units for a day, across all services, may not go above 32. (source: PY02 manual Daily maximum; same-service exclusion found in claims history). Evidence: already paid today: 0, max units: 32, room left: 32. Next steps: The most that can be billed now is 32 units (32 units left under Harbor's daily limit; counted after claims that are paid or likely to be approved). A person decides: bill 32 units now, or don't submit (units above the limit can't be paid for this day). Billed 36. At 32 units the claim would be $195.20.
