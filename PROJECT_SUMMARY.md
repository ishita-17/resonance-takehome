# Claims prediction: what we did, what we found, and what it can't do

## The problem in one paragraph
Home care agencies send claims to three payers: Northwind (PY01), Harbor (PY02) and Summit (PY03). Each payer either pays a claim or denies it with one code, such as D01 "no verified visit". We have about 3,800 old claims with their outcomes, plus 546 new claims that haven't been sent yet. The goal is to predict, for each new claim, whether it will be paid and, if not, which code the payer will give.

> **Wording:** every outcome for a new claim is a prediction, so it is written as "likely to be approved" or "likely to be denied", never as certain.

---

## The steps, in simple words

### Step 1: Clean the data
The files were messy. The same payer was written in different ways, dates came in two formats, and some codes had extra spaces. We made a list of cleaning rules, then let the code apply them the same way every time. We kept the original values next to the cleaned ones, so any change can be traced.

### Step 2: Write down the rules
We read each payer's manual and bulletins and turned every rule into a line in a file. Each line says which payer it applies to, from which date to which date, and where it came from. We also looked through the old claims for rules that weren't written anywhere.

When a claim breaks several rules, the payer reports only one code. So we also worked out which code "wins", by looking at old claims that broke more than one rule.

### Step 3: Build the engine
The engine checks every claim against every rule. It goes through all claims, old and new, in the order they were sent. Along the way it keeps a running record of three things:
- how many units each authorization has left;
- how many units each Harbor patient has been paid for each day;
- which claims have already been sent, so it can spot duplicates.

For old claims it uses what really happened. For new claims it uses its own prediction.

### Step 4: Test it on the old claims
We hid the newest 25% of the old claims. The engine learned which code wins from the older 75% only, then predicted the hidden 25%. We compared its answers with what really happened, and sorted every wrong answer into one of three groups: noise, a labelling quirk, or something to look into.

### Step 5: Predict the new claims
We ran the engine on the 546 new claims and wrote `predictions.csv` in the format the README asks for. A second, more detailed file holds the reasons, the evidence and any warnings.

### Step 6: Suggest fixes
For each claim likely to be denied, the engine suggests a fix for every rule it breaks, not just the one the payer would report. Fixes never add units or make up evidence.
- **Simple fixes are done automatically:** adding a missing authorization number, correcting a modifier, or turning a duplicate into a corrected claim.
- **Some decisions are left to a person:** how many units to bill, and whether to bill part of a claim now or wait.

We re-ran everything with the automatic fixes applied, to see whether a fix changes the outcome of any other claim.

### Step 7: Write explanations
Claude (an AI model) automatically writes 2–4 plain sentences for each claim likely to be denied, using only the facts the engine gives it. Claims likely to be approved get a short fixed sentence. It never decides the outcome. Every number it writes is checked against the facts. If any number doesn't match, a fixed template is used instead.

### Step 8: Prepare for human review
Claims are put into groups by what a person needs to do. The groups are ordered so that the claims closest to their filing deadline, and the biggest amounts, come first.

---

## Results

### Step 1: Cleaning
- 9 different payer names were mapped to 3 payers.
- 2 date formats were turned into 1.
- 32 rows that appeared twice in the old claims were removed. These were export mistakes, not real duplicate claims.
- No unreadable dates. No claim was sent before its date of service.

### Step 2: Rules
- 14 rules were written, each with its payer, dates and source.
- 2 rules were found only in the old claims, not in any manual:
  - **Summit:** from 1 July 2026, units must be whole hours (a multiple of 4). Breaking it gives D10.
  - **Harbor:** the 32-units-a-day limit doesn't count an earlier claim for the same service. In practice, a duplicate is reported as D05 rather than D06.
- **Which code wins:** one order works for Northwind and Harbor:
  `D01 > D09 > D07 > D08 > D04 > D10 > D06 > D02 > D03 > D05`
- **Summit needs its own order.** It reports authorization problems and the whole-hours rule before D09. This held in all 19 old claims where it mattered:
  `D01 > D07 > D08 > D04 > D10 > D09 > D06 > D02 > D03 > D05`

### Step 3: Engine
- Checked against all the old claims, every rule matched what the payers did. No paid claim broke a rule.
- **One combined timeline was essential.** 12 old denials for "authorization has run out" (D02) could only be explained by new claims, sent earlier, that used up the units.
- One new claim (C021301) passes every rule. But an old claim paid later is only possible if C021301 was not paid. So the engine predicts it as likely to be denied, D99 (other), and flags it.

### Step 4: Test on old claims (972 hidden claims)
- Approved or denied predicted correctly: **98.8%**
- Exact code predicted correctly: **98.3%** (99.6% if we ignore D99)
- For comparison, guessing "everything is approved" gets **64.6%**.
- The results were the same whether the running record used real outcomes or the engine's own predictions. So one wrong prediction didn't cause more wrong ones later.
- The 17 wrong answers:
  - 11 were D99s with no pattern (noise);
  - 2 were the whole-hours rule labelled D99 by the payer;
  - 4 were "which code wins" cases whose deciding examples came after the cut-off. The order learned from all old claims gets these right.

### Step 5: New claim predictions
- **376 likely to be approved and 170 likely to be denied** out of 546.
- Denials by code:
  - D01 no visit: 28
  - D05 duplicate: 27
  - D03 too late: 26
  - D09 more units than the visit time: 24
  - D06 daily limit: 18
  - D10 whole hours: 17
  - D02 authorization used up: 13
  - D07 no authorization number: 9
  - D08 wrong authorization: 5
  - D04 wrong modifier: 2
  - D99 other: 1
- By payer: Northwind denies 58 of 190, Harbor 64 of 199, Summit 48 of 157.
- **Money:** $54,064.80 billed in total, of which $36,239.10 is likely to be approved.
- 28 claims are flagged for a person to look at:
  - 17 rely on the whole-hours rule (which Summit sometimes reports as D99);
  - 12 depend on a "which code wins" ranking with few past examples;
  - 2 are linked by a knock-on effect (see step 6);
  - 1 is C021301, the D99 prediction.
  Some claims have more than one flag.

### Step 6: Fixes
Counts below are fix steps, not claims: a claim that breaks several rules has a step for each. Every step uses one safe maximum (visit time, authorization balance, daily limit, whole hours), so steps never disagree.
- 22 automatic fixes:
  - 14 add the correct authorization number;
  - 6 turn a duplicate of a denied past claim into a corrected claim;
  - 2 correct a modifier.

  14 claims are then likely to be approved. The others still have a problem, which gets its own step (for example, the authorization has too few units left).
- 39 claims need a person to set the number of units. The engine shows the most that can be billed.
- 35 claims need a person to choose: bill the most that can be billed now, or hold the claim / don't send it (authorization nearly used up, or over Harbor's daily limit).
- 59 claims need action outside the claim:
  - 34 must be sent before the filing deadline;
  - 8 have a duplicate that is also in this batch, so only one should be sent;
  - 5 have no visit on the date of service but one a day either side, so the date should be checked;
  - 5 have a visit record to fix; 4 have a visit waiting for approval;
  - 2 have no authorization units left, so they must wait for a new authorization;
  - 1 is the D99 claim, to check with the payer.
- 34 claims can't be billed: 20 duplicates of past claims that were paid, and 14 with no visit record at all.
- **One knock-on effect:** fixing C019627's authorization number would make C019010 likely to be denied (D02). Both are flagged.
- **14 corrected claims:** 12 now pass. 2 are still likely to be denied:
  - C021766 still bills 21 units to Summit. At most 20 can be billed.
  - C021797 is likely to be denied D02, because its authorization has run out.

### Step 7: Explanations
- Claude Opus 5.5 explains each of the 170 claims likely to be denied. 169 passed the number check; 1 failed it and used the fixed template instead.
- Claims likely to be approved get a one-line fixed sentence.

### Step 8: Review groups
| Group | Claims |
|---|---|
| Approve in bulk | 375 |
| Quick approve (fix doesn't change the amount) | 14 |
| Set units | 34 |
| Choose: bill what's left now, or hold | 32 |
| Action needed outside the claim | 56 |
| Confirm write-off | 34 |
| Check flag | 1 |

---

## Limitations

### About the predictions
- **D99 can't be predicted.** About 1.6% of old claims were D99 with no pattern. This puts a ceiling of roughly 98% on accuracy.
- **The whole-hours rule is reported two ways.** Summit used D10 in 35 cases and D99 in 12. We always predict D10, so we expect the code to be wrong about 1 time in 4 for these 17 claims.
- **Some "which code wins" rankings rest on very few examples.** For example, D05 vs D03 has only 1 example. 12 new claims depend on rankings like this and are flagged. The time-split test showed that with less data, this is where the engine goes wrong.
- **Two rules come only from the old claims,** not from any manual: Summit's whole-hours rule and Harbor's daily-limit detail. They fit this data perfectly but could be wrong elsewhere. A person should confirm them with the payers.
- **Claims sent on the same day are ordered by claim ID.** This is an assumption. Nothing in the data contradicts it, but it was never directly proven.
- **Dates like 09/10/2026 are read as US format (month/day).** No date broke a check under that reading, but each one wasn't proven individually.

### About the method
- **The C021301 prediction uses a quirk of this dataset.** The old claims run later in time than some new claims, so a later outcome can reveal an earlier one. In real use, future outcomes are never known, and this check would find nothing.
- **The test isn't fully blind.** The rules (including the two found in the old claims) were written after looking at all of the old claims. Only the "which code wins" order was learned from the older 75% alone.
- **New claims depend on each other.** A new claim's prediction uses earlier new claims' predictions. One wrong prediction could affect later claims on the same authorization or patient-day. The test showed no carry-over, but this risk can't be measured for the new claims themselves.
- **There is no "today" in the data.** For the 26 late claims (D03), we can't tell whether the deadline has already passed. A person has to judge it.
- **No confidence scores.** Each prediction says "likely", but not how likely. A score could be worked out from how often similar past predictions were right. But most groups have too few past examples to give a trustworthy number (some have only 1–7). The numbers would also be flattered because the rules were written using the same past claims. This needs more data, ideally real outcomes for the new claims, before it's worth adding.
- **The near-limit flag never fires.** It was meant to flag claims close to a limit, but the old claims have enough examples at every limit (23 to 501) to show those limits are applied exactly. So it's kept, but currently flags nothing.

### About what was not built
- **No sign-off yet.** The cleaning rules, the payer rules and the code order were drafted by an AI and have an empty `approved_by`. A person must check them before real use.
- **The review is a set of spreadsheet files, not an app.** There's no screen for entering units, no automatic re-check after a person changes a claim, no log of who approved what, and no loop that learns from real outcomes. These were in the design (step 8) but not built.
- **The explanations have limits.** The number check catches wrong numbers but not wrong reasoning in words. Explanations cost money per run, and they send claim details to an outside service. That's fine for this made-up data, but real patient data would need the right agreements first.
- **Older Python.** The computer runs Python 3.9, so only an older version of the Anthropic library could be installed.

---

## How to run
```bash
pip install pandas anthropic
export ANTHROPIC_API_KEY=your-key
python3 -m engine.run                 # predict; Claude explains each claim likely to be denied
```
Without an API key, the engine asks first. If you continue, it uses fixed templates instead of Claude, which are harder to read.

To view the website with the **Ask Claude to explain** button (a full explanation for claims likely to be approved, on request, shown on screen only), run `python3 website/serve.py`.
Results: `predictions.csv` and the `outputs/` folder. See `engine/README.md` for how the code is organised.
