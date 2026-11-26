"""Run the whole pipeline.

    python3 -m engine.run    # Claude explains every claim likely to be denied
                             # (needs `pip install anthropic` and ANTHROPIC_API_KEY).
                             # Without a key it asks before continuing without Claude.
    python3 -m engine.run --without-claude   # skip the question (e.g. in scripts)

Outputs:
    predictions.csv                     claim_id,status,denial_code (README format)
    outputs/predictions_detailed.csv    evidence, flags, fixes, explanation per claim
    outputs/review_queue.csv            claims needing a human, in priority order
    outputs/knock_on.csv                other claims whose prediction changes if fixes are applied
    outputs/evaluation.md               time-split test and in-sample fit
    outputs/evaluation_mismatches.csv   test-period mismatches with triage
    outputs/data_issues.csv             problems found while cleaning
"""
import argparse
import json
from pathlib import Path

import pandas as pd

from . import evaluate as E
from .clean import ROOT, load_all, load_cleaning_rules
from .consistency import infer
from .engine import Engine, load_precedence
import sys

from .precedence import reported_reason
from .explain import CODE_MEANING, NO_CLAUDE_NOTE, claude_status, explain_all
from .fixes import suggest

OUT = ROOT / "outputs"
# Predictions are never certain, so outputs say "likely to be ...".
APPROVED, DENIED = "likely to be approved", "likely to be denied"
LABEL = {"paid": APPROVED, "denied": DENIED}


def outcome_phrase(code):
    """'' or 'paid' -> likely to be approved; a code -> likely to be denied (code)."""
    return APPROVED if code in ("", "paid") else f"{DENIED} ({code})"
HISTORY_ONLY = "Found in claims history"

REVIEW_GROUPS = {
    "paid_ok": "1 approve in bulk",
    "automatic": "2 quick approve (fix doesn't change amount)",
    "human_units": "3 set units",
    "human_choice": "4 choose: bill what's left now, or hold",
    "action_needed": "5 action needed outside the claim",
    "write_off": "6 confirm write-off",
    "flag_only": "7 check flag",
}


def clean_evidence(ev):
    ev = {k: v for k, v in (ev or {}).items() if k != "rule_id"}
    if "unverified_visits" in ev:
        ev["unverified_visits"] = [f"{v[0]} ({v[1]}, {v[2]:.0f} min)" for v in ev["unverified_visits"]]
        if not ev["unverified_visits"]:
            ev["unverified_visits"] = "none"
    return ev


def alt_code_stats(history):
    am = history[history["remark"].str.lower().str.contains("amendment 3")]
    return int((am["denial_code"] == "D99").sum()), len(am)


def filing_deadline(engine, claim):
    for r in engine.rules:
        if r["type"] == "timely_filing" and engine._active(r, claim):
            return (claim["date_of_service"] + pd.Timedelta(days=r["params"]["days"])).date().isoformat()
    return ""


NEAR_LIMIT = {
    "filing_days_spare": "Within 1 day of the filing deadline ({v:+.0f} days spare).",
    "evv_minutes_spare": "Within 1 minute of the verified time needed for the billed units ({v:+.0f} min spare).",
    "auth_units_spare": "Within 1 unit of the authorization balance ({v:+.0f} spare).",
    "daily_units_spare": "Within 1 unit of the daily maximum ({v:+.0f} spare).",
}
MIN_CONFIRMED = 20


def boundary_trust(res, history):
    """For each limit, is the boundary proven by history? A boundary is trusted when
    at least MIN_CONFIRMED history claims within 1 of it were all predicted right."""
    from .precedence import reported_reason
    h = history[["claim_id", "denial_code", "remark"]].merge(res, on="claim_id")
    h["reported"] = h.apply(reported_reason, axis=1)
    h = h[h["reported"] != "D99"]
    trust = {}
    for key in NEAR_LIMIT:
        near = h[h["margins"].map(lambda m: key in m and abs(m[key]) <= 1)]
        right = (near["pred_code"] == near["reported"]).sum()
        trust[key] = {"near_limit_cases": len(near), "right": int(right),
                      "trusted": len(near) >= MIN_CONFIRMED and right == len(near)}
    return trust


def build_flags(r, claim, engine, rule_by_id, notes, alt, original, trust):
    flags = []
    m = r["margins"]
    for key, text in NEAR_LIMIT.items():
        if key in m and abs(m[key]) <= 1 and not trust[key]["trusted"]:
            flags.append(text.format(v=m[key]) + f" History has only {trust[key]['near_limit_cases']} cases this close.")
    if r["uncertain_vs"]:
        flags.append(f"The reported code depends on ranking {r['pred_code']} above "
                     f"{', '.join(r['uncertain_vs'])}, which has little history behind it.")
    code = r["pred_code"]
    if code and code in r["violations"]:
        rule = rule_by_id[r["violations"][code]["rule_id"]]
        if HISTORY_ONLY in rule["source"]:
            flags.append(f"Relies on a rule found only in the claims history ({rule['id']}), not in a manual.")
    if code == "D10":
        flags.append(f"Summit reported this rule as D99 in {alt[0]} of {alt[1]} past cases.")
    if claim["claim_id"] in notes:
        flags.append(notes[claim["claim_id"]])
    # Use the real reason: a D99 with an "amendment 3" remark was really the whole-hours rule (D10).
    orig_reason = reported_reason(original) if original is not None else ""
    if orig_reason and orig_reason in r["violations"]:
        flags.append(f"Corrected claim does not fix the original denial reason ({orig_reason} on "
                     f"{original['claim_id']}).")
    return flags


def main(use_claude=True):
    OUT.mkdir(exist_ok=True)
    data = load_all()
    hist, new = data["history"], data["to_check"]
    prec = load_precedence()
    rules_cfg = json.loads((Path(__file__).parent / "config" / "rules.json").read_text())
    warnings = [f"{name} has not been signed off (approved_by is empty)"
                for name, cfg in [("cleaning.json", load_cleaning_rules()), ("rules.json", rules_cfg),
                                  ("precedence.json", prec)] if not cfg.get("approved_by")]

    engine = Engine(data, precedence=prec)
    rule_by_id = {r["id"]: r for r in engine.rules}
    allc = pd.concat([hist, new], ignore_index=True)
    use_actual = (allc["source"] == "history").tolist()

    forced, notes = infer(engine, allc, use_actual)
    res, _ = engine.run(allc, use_actual, forced=forced)
    res_new = new.merge(res, on="claim_id", how="left")  # keeps claims_to_check order

    # README-format predictions.
    pred = res_new[["claim_id", "pred_status", "pred_code"]].rename(
        columns={"pred_status": "status", "pred_code": "denial_code"})
    pred["status"] = pred["status"].map(LABEL)
    pred.to_csv(ROOT / "predictions.csv", index=False)

    # Fixes and knock-on effects.
    hist_by_id = hist.set_index("claim_id")
    fix_df, knock = suggest(engine, allc, use_actual, res, forced, hist_by_id)
    fix_by_id = fix_df.set_index("claim_id").to_dict("index") if len(fix_df) else {}
    knock.to_csv(OUT / "knock_on.csv", index=False)

    alt = alt_code_stats(hist)
    trust = boundary_trust(res, hist)

    # Knock-on notes: tie each changed claim to the fixed claims that share its authorization or patient-day.
    knock_notes = {}
    if len(knock):
        fixed_ids = [c for c, f in fix_by_id.items() if f.get("auto_fixed")]
        new_by_id = new.set_index("claim_id")
        daily_max_payers = {p for r in engine.rules if r["type"] == "daily_max" for p in r["payers"]}
        for k in knock.to_dict("records"):
            kc = new_by_id.loc[k["claim_id"]]
            # Linked by a shared (non-blank) authorization, or the same patient-day for daily-limit payers.
            causes = [c for c in fixed_ids
                      if (kc["auth_id"] and fix_by_id[c]["auto_fixed"]["auth_id"] == kc["auth_id"]) or
                      (kc["payer"] in daily_max_payers and new_by_id.at[c, "payer"] == kc["payer"]
                       and new_by_id.at[c, "patient_id"] == kc["patient_id"]
                       and new_by_id.at[c, "date_of_service"] == kc["date_of_service"])]
            by = ", ".join(causes) or "another fixed claim"
            knock_notes.setdefault(k["claim_id"], []).append(
                f"If the automatic fix to {by} is applied, this claim changes from "
                f"{outcome_phrase(k['before'])} to {outcome_phrase(k['after'])}.")
            for c in causes:
                knock_notes.setdefault(c, []).append(
                    f"Applying this claim's automatic fix changes {k['claim_id']} from "
                    f"{outcome_phrase(k['before'])} to {outcome_phrase(k['after'])}.")
    rows = []
    for claim, r in zip(new.to_dict("records"), res_new.to_dict("records")):
        code = r["pred_code"]
        original = None
        if claim["frequency_code"] == "7" and claim["original_claim_id"] in hist_by_id.index:
            original = dict(hist_by_id.loc[claim["original_claim_id"]], claim_id=claim["original_claim_id"])
        flags = build_flags(r, claim, engine, rule_by_id, notes, alt, original, trust)
        flags += knock_notes.get(claim["claim_id"], [])
        fx = fix_by_id.get(claim["claim_id"], {})
        steps = list(fx.get("steps", []))
        if code == "D99":
            steps.append({"code": "D99", "type": "action_needed",
                          "text": "No rule explains the denial, so there is nothing to correct on the claim. "
                                  "Check with the payer before submitting."})
        if code and code in r["violations"]:
            rule = rule_by_id[r["violations"][code]["rule_id"]]
            # Notes after "History:" in rules.json are for rule maintainers, not for readers.
            rule_text = rule["text"].split(" History:")[0]
            rule_source, evidence = rule["source"], clean_evidence(r["violations"][code])
        elif code == "D99":
            rule_text = "No rule explains a denial; the claims history shows this claim was not paid."
            rule_source, evidence = "History consistency check", {}
        else:
            rule_text = rule_source = ""
            evidence = {}

        if code == "" and not flags:
            group = "paid_ok"
        elif steps:
            group = max((x["type"] for x in steps), key=list(REVIEW_GROUPS).index)
        else:
            group = "flag_only"
        after = ""
        if fx.get("auto_fixed"):
            after = f"after automatic fixes: {outcome_phrase(fx['after_auto_code'])}"
        rows.append({
            "claim_id": claim["claim_id"], "agency_id": claim["agency_id"], "payer": claim["payer"],
            "patient_id": claim["patient_id"], "service_code": claim["service_code"],
            "date_of_service": claim["date_of_service"].date().isoformat(),
            "submitted_date": claim["submitted_date"].date().isoformat(),
            "units": claim["units"], "billed_amount": claim["billed_amount"],
            "frequency_code": claim["frequency_code"], "original_claim_id": claim["original_claim_id"],
            "status": LABEL[r["pred_status"]], "denial_code": code,
            "code_meaning": CODE_MEANING.get(code, ""),
            "rule_id": r["violations"].get(code, {}).get("rule_id", "HISTORY-CONSISTENCY" if code == "D99" else ""),
            "rule_text": rule_text, "rule_source": rule_source, "evidence": evidence,
            "other_codes": [c for c in r["violations"] if c != code],
            "alt_code_note": (f"Summit sometimes reports this rule as D99 instead ({alt[0]} of {alt[1]} past cases)."
                              if code == "D10" else ""),
            "flags": flags,
            "fix_steps": steps, "after_auto_fix": after,
            "auto_fixed_claim": {k: (v.date().isoformat() if hasattr(v, "date") else v)
                                 for k, v in (fx.get("auto_fixed") or {}).items()
                                 if k in ("claim_id", "units", "auth_id", "modifier", "frequency_code", "original_claim_id")},
            "expected_payment": claim["billed_amount"] if code == "" else 0.0,
            "filing_deadline": filing_deadline(engine, claim),
            "review_group": REVIEW_GROUPS[group],
        })

    explanations = explain_all(rows, use_claude=use_claude)
    for row, (text, src) in zip(rows, explanations):
        row["explanation"], row["explanation_source"] = text, src

    detailed = pd.DataFrame(rows)
    out = detailed.copy()
    for col in ["evidence", "other_codes", "flags", "fix_steps", "auto_fixed_claim"]:
        out[col] = out[col].map(lambda v: json.dumps(v, default=str) if v else "")
    out["fix_steps"] = detailed["fix_steps"].map(lambda s: " | ".join(f"[{x['type']}] {x['text']}" for x in s))
    out["flags"] = detailed["flags"].map(lambda f: " | ".join(f))
    out.to_csv(OUT / "predictions_detailed.csv", index=False)

    # Review queue: everything except bulk approvals; earliest deadline, then money, then flags.
    q = out[detailed["review_group"] != REVIEW_GROUPS["paid_ok"]].copy()
    # Claims with a filing deadline come first, soonest first. Harbor has no deadline, so its claims
    # follow, ordered by amount.
    q["_deadline"] = pd.to_datetime(q["filing_deadline"].replace("", None)).fillna(pd.Timestamp("2100-01-01"))
    q["_nflags"] = detailed.loc[q.index, "flags"].map(len)
    q = q.sort_values(["_deadline", "billed_amount", "_nflags"], ascending=[True, False, False])
    q[["claim_id", "review_group", "filing_deadline", "billed_amount", "status", "denial_code", "flags",
       "fix_steps", "after_auto_fix", "explanation", "explanation_source"]].to_csv(OUT / "review_queue.csv", index=False)

    data["issues"].to_csv(OUT / "data_issues.csv", index=False)

    # Evaluation.
    split = E.time_split(data)
    fit = E.full_fit(data, prec)
    report = E.report(split, fit)
    report += "\n## Near-limit flags\n\nA limit is flagged only if history has fewer than " \
              f"{MIN_CONFIRMED} claims within 1 of it, or any of them was predicted wrong.\n\n" \
              "| Limit | History claims within 1 | Predicted right | Flag near it? |\n|---|---|---|---|\n"
    for k, t in trust.items():
        report += f"| {k} | {t['near_limit_cases']} | {t['right']} | {'no' if t['trusted'] else 'yes'} |\n"
    (OUT / "evaluation.md").write_text(report)
    mis = split["modes"]["predicted"]
    mis = mis[mis["triage"] != ""][["claim_id", "payer", "actual", "pred", "triage"]]
    mis.to_csv(OUT / "evaluation_mismatches.csv", index=False)

    # Console summary.
    for w in warnings:
        print("WARNING:", w)
    print(f"\nPredicted {len(pred)} claims: "
          f"{(pred['status'] == APPROVED).sum()} {APPROVED}, {(pred['status'] == DENIED).sum()} {DENIED}")
    print(pred["denial_code"].replace("", APPROVED).value_counts().to_string())
    print("\nReview groups:")
    print(detailed["review_group"].value_counts().sort_index().to_string())
    print(f"\nFlagged claims: {(detailed['flags'].map(len) > 0).sum()}")
    print(f"Knock-on changes if automatic fixes are applied: {len(knock)}")
    print("Explanations:", detailed["explanation_source"].value_counts().to_dict())
    s = E._score(split["modes"]["predicted"])
    print(f"\nTime-split test ({s['claims']} claims): approved/denied right {s['status_accuracy']:.1%}, "
          f"code right {s['code_accuracy']:.1%}")
    print("Wrote predictions.csv and outputs/")
    from .samples import main as samples
    from .validate import main as validate
    samples()
    if validate():
        print("Some output checks FAILED. Fix them before using these results.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Predict likely outcomes for claims_to_check.csv.")
    ap.add_argument("--without-claude", action="store_true",
                    help="continue without Claude if no API key is set, without asking")
    args = ap.parse_args()

    use_claude = True
    problem = claude_status()
    if problem:
        print(f"Claude can't be used: {problem}.")
        print(NO_CLAUDE_NOTE)
        if args.without_claude:
            answer = "y"
        elif sys.stdin.isatty():
            try:
                answer = input("Add a key and re-run (recommended), or continue without Claude? "
                               "Type 'y' to continue without Claude: ").strip().lower()
            except (EOFError, KeyboardInterrupt):
                answer = ""
                print()
        else:
            answer = ""
            print("Not running interactively. Set ANTHROPIC_API_KEY, or re-run with --without-claude.")
        if answer not in ("y", "yes"):
            print("Stopped. Nothing was changed.")
            sys.exit(1)
        use_claude = False
        print("Continuing without Claude.\n")
    main(use_claude=use_claude)
