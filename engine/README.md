# Claims prediction engine

Predicts whether each claim in `claims_to_check.csv` is likely to be approved or likely to be denied, and with which code. Outputs say "likely to be approved" / "likely to be denied" because these are predictions, not decisions.

## Run

```bash
python3 -m engine.derive_precedence   # work out the code order from history -> config/precedence.json (for sign-off)
python3 -m engine.run                 # full pipeline; Claude explains each likely denial (needs `pip install anthropic` + ANTHROPIC_API_KEY)
                                      # no key: asks first; `--without-claude` continues with templates, no Claude calls
```

## Pipeline

| Step | File | What it does |
|---|---|---|
| 1 Clean | `clean.py`, `config/cleaning.json` | Payer aliases, dates, text fields; drops 32 repeated history rows; keeps raw values |
| 2 Rules | `config/rules.json` | Dated rules per payer with sources. Two found only in history: Summit whole-hours (D10) and Harbor's daily total ignoring same-service claims |
| 2 Order | `precedence.py`, `config/precedence.json` | Code order from history claims that broke several rules. One shared order; Summit has its own (auth and whole-hours before D09) |
| 3 Engine | `engine.py` | One timeline (submitted date, then claim ID); running record of auth units, Harbor daily units, claims seen. History uses known outcomes, new claims use predictions |
| 3 Consistency | `consistency.py` | If a later paid history claim proves a new claim wasn't paid, predict D99 and flag it |
| 4 Test | `evaluate.py` | Time split (order learned on train only), record updated with predictions and with known outcomes; mismatch triage |
| 6 Fixes | `fixes.py` | Fix steps per broken rule; automatic fixes re-run on a fresh record to show knock-on effects |
| 7 Explain | `explain.py` | Claude explains each likely denial from the engine's facts only; numbers checked; template if a check fails or Claude is unavailable |
| 8 Review | `run.py` | Review groups, priority queue, flags |

## Website

`python3 website/serve.py` serves the site locally and powers the **Ask Claude to explain** button in the claim lookup (claims likely to be approved only). The API key stays in the helper, and answers are shown on screen only, not saved.

## Outputs

- `predictions.csv`: README format (`claim_id,status,denial_code`)
- `outputs/predictions_detailed.csv`: rule, evidence, other broken rules, alternative code, flags, fixes, explanation
- `outputs/review_queue.csv`: everything not approved in bulk, earliest filing deadline first, then amount
- `outputs/evaluation.md`, `outputs/evaluation_mismatches.csv`, `outputs/knock_on.csv`, `outputs/data_issues.csv`

## Sign-off

`cleaning.json`, `rules.json` and `precedence.json` each have `approved_by`. The run warns until a human fills them in.
