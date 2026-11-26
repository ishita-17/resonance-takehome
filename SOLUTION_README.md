# Claim outcome predictor

## What it does
Predicts whether each of the **546 new claims** in `claims_to_check.csv` is **likely to be approved** or **likely to be denied**, and gives the denial code (when relevant).

## The data
- **3,830 past claims** (`claims_history.csv`, 3,862 rows minus 32 repeated rows). Their outcomes are known, so they were used to build and test the engine:
  - **Training: the older 2,858 (75%).** Used to learn which code a payer reports when a claim breaks several rules.
  - **Testing: the newest 972 (25%).** Hidden from training, then predicted: 98.8% right on approved vs denied, 98.3% on the exact code.
- **546 new claims** (`claims_to_check.csv`). Their outcomes are unknown. These are what the engine predicts.

## Design
1. **Clean:** fix payer names, dates and codes.
2. **Rules:** write each payer rule with its dates and source, and learn which code wins from past claims.
3. **Engine:** check every claim in submission order, tracking authorization units, daily units and duplicates.
4. **Test:** score the engine on the hidden 972 past claims and fix rules where it's wrong.
5. **Predict:** give each new claim (the new 546 claims) a likely outcome and one code.
6. **Fix:** suggest a fix for each problem. A person sets units and makes billing choices.
7. **Explain:** Claude writes the reason in plain English for each claim likely to be denied.
8. **Review:** group claims for a person, who approves and sends them.

## How to run
1. **Install:** Python 3.9+, pandas and the Anthropic library (`pip install pandas anthropic`).
2. **Set your Claude API key:** `export ANTHROPIC_API_KEY=your-key`.
3. **Open a terminal in the project folder** (the one with `claims_to_check.csv`).
4. **Run the engine:**
   ```bash
   python3 -m engine.run
   ```
   Takes about a minute. Claude automatically explains each claim likely to be denied (a few dollars per run). Claims likely to be approved get a short fixed sentence.

   **No API key?** The engine stops and asks before doing anything. If you choose to continue, it makes no Claude calls and uses fixed templates, which are accurate but hard to read.
5. **Check the outputs:**
   - `predictions.csv`: one line per claim (claim ID, likely outcome, denial code).
   - `outputs/predictions_detailed.csv`: the reason, evidence and suggested fix for each claim.
   - `outputs/review_queue.csv`: claims that need a person, most urgent first.
   - `outputs/evaluation.md`: how accurate it was on past claims.
6. **View the website:** run `python3 website/build_search_data.py` to refresh its data, then `python3 website/serve.py`, which opens the site in your browser. In **Results → Look up a claim**, claims likely to be approved have an **Ask Claude to explain** button for a full explanation on request (shown on screen only, not saved). Claims likely to be denied already show Claude's explanation. Opening `website/index.html` directly also works, but without that button.

## Assumptions
- Slash dates are US format (month/day/year).
- Repeated history rows are export errors and were removed.
- Only verified visits count. A visit belongs to its clock-in day.
- Rules apply by date of service.
- Claims are processed in submission order. Only paid claims use up authorization units.
- Summit's whole-hours rule (from 1 Jul 2026) was found in past denials, not in a manual.
- D99 "other" denials are random, so they're predicted only when the history proves one (1 claim).
