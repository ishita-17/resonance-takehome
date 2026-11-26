"""Automatic checks on the outputs. Runs at the end of every engine run, or on its own:

    python3 -m engine.validate

Catches the kinds of mistakes a quick read misses: impossible advice ("bill 0 units"),
facts stated for the wrong payer, files that disagree with each other, and so on.
Writes outputs/checks.md and returns the number of failed checks.
"""
import re
import sys

import pandas as pd

from .clean import ROOT

OUT = ROOT / "outputs"
APPROVED, DENIED = "likely to be approved", "likely to be denied"
CODES = {f"D{n:02d}" for n in range(1, 11)} | {"D99"}
PAYER_NAME = {"PY01": "Northwind", "PY02": "Harbor", "PY03": "Summit"}
NO_DEADLINE = {"PY02"}
READ_COLS = ["fix_steps", "flags", "explanation", "after_auto_fix", "rule_text", "alt_code_note"]

# (name, pattern, applies to payer or None): text that must never appear in what people read
BAD_TEXT = [
    ("offers to bill 0 units", re.compile(r"bill 0 units"), None),
    ("a $0.00 amount", re.compile(r"\$0\.00"), None),
    # "None" only in technical positions, so English such as "None of our rules" is fine
    ("a raw missing value (nan/None)", re.compile(r"\b(nan|NaT|null)\b|[:=(]\s*None\b|\bNone[,)]"), None),
    ("empty brackets", re.compile(r"\(\s*\)|\[\s*\]|\{\s*\}"), None),
    ("internal rule note shown to readers", re.compile(r"\bHistory:"), None),
    ("a filing deadline for a payer that has none",
     re.compile(r"before the filing deadline|watch the filing deadline|filing deadline 20\d\d|limit is \d+ \(deadline"), "PY02"),
]


def run_checks():
    results = []

    def check(name, failures):
        results.append((name, failures))

    new = pd.read_csv(ROOT / "claims_to_check.csv", dtype=str)
    pred = pd.read_csv(ROOT / "predictions.csv", dtype=str, keep_default_na=False)
    det = pd.read_csv(OUT / "predictions_detailed.csv", dtype=str, keep_default_na=False)
    queue = pd.read_csv(OUT / "review_queue.csv", dtype=str, keep_default_na=False)

    # predictions.csv
    check("predictions.csv has exactly the claims in claims_to_check.csv",
          [] if list(pred["claim_id"]) == list(new["claim_id"]) else ["claim IDs or order differ"])
    check("predictions.csv has the README columns",
          [] if list(pred.columns) == ["claim_id", "status", "denial_code"] else [str(list(pred.columns))])
    check("every status is 'likely to be approved' or 'likely to be denied'",
          list(pred.loc[~pred["status"].isin([APPROVED, DENIED]), "claim_id"]))
    check("approved claims have no code; denied claims have a valid code",
          list(pred.loc[((pred["status"] == APPROVED) & (pred["denial_code"] != "")) |
                        ((pred["status"] == DENIED) & ~pred["denial_code"].isin(CODES)), "claim_id"]))

    # files agree with each other
    m = pred.merge(det[["claim_id", "status", "denial_code"]], on="claim_id", suffixes=("", "_d"))
    check("detailed file agrees with predictions.csv",
          list(m.loc[(m["status"] != m["status_d"]) | (m["denial_code"] != m["denial_code_d"]), "claim_id"]))
    non_bulk = set(det.loc[~det["review_group"].str.startswith("1 "), "claim_id"])
    check("review queue holds exactly the claims that need a person",
          sorted(non_bulk ^ set(queue["claim_id"])))
    dq = queue.merge(det, on="claim_id", suffixes=("", "_d"))
    check("review queue agrees with the detailed file",
          list(dq.loc[(dq["review_group"] != dq["review_group_d"]) | (dq["fix_steps"] != dq["fix_steps_d"]) |
                      (dq["explanation"] != dq["explanation_d"]), "claim_id"]))

    # each claim makes sense
    check("every claim has an explanation", list(det.loc[det["explanation"].str.strip() == "", "claim_id"]))
    check("Claude is only used for claims likely to be denied",
          list(det.loc[(det["explanation_source"] == "llm") & (det["status"] != DENIED), "claim_id"]))
    check("every claim likely to be denied has a next step",
          list(det.loc[(det["status"] == DENIED) & (det["fix_steps"] == ""), "claim_id"]))
    check("claims likely to be approved with no flags are approved in bulk",
          list(det.loc[(det["status"] == APPROVED) & (det["flags"] == "") &
                       ~det["review_group"].str.startswith("1 "), "claim_id"]))
    check("no filing deadline is shown for payers without one",
          list(det.loc[det["payer"].isin(NO_DEADLINE) & (det["filing_deadline"] != ""), "claim_id"]))

    check("'quick approve' claims are likely to be approved after their automatic fix",
          list(det.loc[det["review_group"].str.startswith("2 ") &
                       (det["after_auto_fix"] != "after automatic fixes: likely to be approved"), "claim_id"]))
    bad_units = []
    for r in det.to_dict("records"):
        for n in re.findall(r"(?:at most|bill|is) (\d+) units", r["fix_steps"]):
            n = int(n)
            if n > int(r["units"]) or (r["payer"] == "PY03" and r["date_of_service"] >= "2026-07-01" and n % 4):
                bad_units.append(r["claim_id"])
    check("no suggested unit amount is above what was billed or breaks Summit's whole-hours rule", sorted(set(bad_units)))
    past = set(pd.read_csv(ROOT / "claims_history.csv", dtype=str)["claim_id"])
    cited = [r["claim_id"] for r in det.to_dict("records")
             for cid in re.findall(r"(C\d{6}) (?:for the same service and date was already paid|was denied)", r["fix_steps"])
             if cid not in past]
    check("'already paid' / 'was denied' only refers to past claims with real outcomes", cited)

    # text people read
    for name, pattern, payer in BAD_TEXT:
        bad = []
        for r in det.to_dict("records"):
            if payer and r["payer"] != payer:
                continue
            if any(pattern.search(r[c]) for c in READ_COLS if r[c]):
                bad.append(r["claim_id"])
        check(f"no text contains {name}", bad)
    wrong_payer = [r["claim_id"] for r in det.to_dict("records")
                   if any(n in r[c] for c in READ_COLS for p, n in PAYER_NAME.items() if p != r["payer"] and r[c])]
    check("no text names a different payer", wrong_payer)
    return results


def main():
    results = run_checks()
    failed = [(n, f) for n, f in results if f]
    lines = ["# Output checks", "", f"{len(results) - len(failed)} of {len(results)} checks passed.", "",
             "| Check | Result |", "|---|---|"]
    for name, f in results:
        lines.append(f"| {name} | {'PASS' if not f else 'FAIL: ' + ', '.join(f[:8]) + (' …' if len(f) > 8 else '')} |")
    (OUT / "checks.md").write_text("\n".join(lines) + "\n")
    print(f"Output checks: {len(results) - len(failed)} of {len(results)} passed (see outputs/checks.md).")
    for name, f in failed:
        print(f"  FAIL: {name}: {', '.join(f[:8])}{' …' if len(f) > 8 else ''}")
    return len(failed)


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
