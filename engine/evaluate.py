"""Step 4: test the engine on the history with a time split.

The precedence order is worked out from the earlier part of the history only
(train), then claims in the later part (test) are predicted. Two ways of
updating the running record for test claims:
  - predicted: test claims update the record with the engine's predictions,
    as in real use, so errors carry forward;
  - actual: test claims update the record with their known outcomes, which
    isolates rule errors from carried-over errors.
Every mismatch is given a suggested triage: noise, labelling, or investigate.
"""
import pandas as pd

from . import precedence as P
from .engine import Engine

GUESS = ["D05", "D03", "D07", "D08", "D04", "D01", "D09", "D10", "D06", "D02"]


def _score(df):
    """df has 'actual' and 'pred' codes ('' = paid)."""
    status_ok = (df["actual"] == "") == (df["pred"] == "")
    code_ok = df["actual"] == df["pred"]
    return {"claims": len(df), "status_accuracy": status_ok.mean(), "code_accuracy": code_ok.mean()}


def triage(row):
    if row["actual"] == "D99" and row["pred"] == "D10":
        return "labelling: payer used D99 for the whole-hours rule"
    if row["actual"] == "D99":
        return "noise: unpredictable D99"
    return "investigate: possible missing or wrong rule"


def time_split(data, train_share=0.75):
    hist, new = data["history"], data["to_check"]
    allc = pd.concat([hist, new], ignore_index=True)
    is_hist = (allc["source"] == "history")
    cutoff = hist["submitted_date"].quantile(train_share).normalize()
    is_train = is_hist & (allc["submitted_date"] < cutoff)
    is_test = is_hist & ~is_train

    # Precedence from train claims only.
    probe = Engine(data, precedence={"order": GUESS})
    res, _ = probe.run(allc, is_hist.tolist())
    train_rows = allc.loc[is_train, ["claim_id", "payer", "denial_code", "remark"]].merge(res, on="claim_id")
    prec = P.derive(train_rows, GUESS, write=False, note=f"history submitted before {cutoff.date()}")
    eng = Engine(data, precedence=prec)

    out = {"cutoff": cutoff.date().isoformat(), "precedence": prec, "modes": {}}
    test_ids = allc.loc[is_test, ["claim_id", "payer", "denial_code", "remark"]]
    for mode, use_actual in [("predicted", (is_hist & is_train).tolist()), ("actual", is_hist.tolist())]:
        res, _ = eng.run(allc, use_actual)
        df = test_ids.merge(res, on="claim_id").rename(columns={"denial_code": "actual", "pred_code": "pred"})
        df["triage"] = [triage(r) if r["actual"] != r["pred"] else "" for r in df.to_dict("records")]
        out["modes"][mode] = df
    return out


def full_fit(data, prec):
    """In-sample: every history claim, known outcomes in the record."""
    allc = pd.concat([data["history"], data["to_check"]], ignore_index=True)
    eng = Engine(data, precedence=prec)
    res, _ = eng.run(allc, (allc["source"] == "history").tolist())
    df = data["history"][["claim_id", "payer", "denial_code", "remark"]].merge(res, on="claim_id")
    return df.rename(columns={"denial_code": "actual", "pred_code": "pred"})


def _pct(x):
    return f"{100 * x:.1f}%"


def report(split, fit):
    lines = ["# Evaluation on claims history", ""]
    lines += [f"Train: history submitted before **{split['cutoff']}**; test: history submitted on or after it.",
              "The precedence order used here was worked out from train claims only.", ""]
    prec = split["precedence"]
    lines += [f"Train-derived shared order: `{' > '.join(prec['order'])}`"]
    for payer, order in prec["payer_orders"].items():
        lines += [f"Train-derived {payer} order: `{' > '.join(order)}`"]
    lines += [""]

    rows = []
    for mode, df in split["modes"].items():
        s = _score(df)
        no99 = df[df["actual"] != "D99"]
        s2 = _score(no99)
        allpaid = _score(df.assign(pred=""))
        rows.append(f"| {mode} | {s['claims']} | {_pct(s['status_accuracy'])} | {_pct(s['code_accuracy'])} | "
                    f"{_pct(s2['code_accuracy'])} | {_pct(allpaid['code_accuracy'])} |")
    lines += ["## Test-period results", "",
              "| Record updated with | Claims | Approved/denied right | Code right | Code right, excl. D99 | Baseline: predict all approved |",
              "|---|---|---|---|---|---|"] + rows + [""]

    df = split["modes"]["predicted"]
    lines += ["## By payer (test, record updated with predictions)", "", "| Payer | Claims | Approved/denied right | Code right |", "|---|---|---|---|"]
    for payer, g in df.groupby("payer"):
        s = _score(g)
        lines.append(f"| {payer} | {s['claims']} | {_pct(s['status_accuracy'])} | {_pct(s['code_accuracy'])} |")
    lines += [""]

    lines += ["## Predicted vs actual code (test, record updated with predictions)", ""]
    ct = pd.crosstab(df["actual"].replace("", "approved"), df["pred"].replace("", "approved"),
                     rownames=["actual"], colnames=["predicted"])
    lines += ["| actual \\ predicted | " + " | ".join(ct.columns) + " |",
              "|---" * (len(ct.columns) + 1) + "|"]
    for idx, r in ct.iterrows():
        lines.append(f"| {idx} | " + " | ".join(str(v) if v else "·" for v in r.values) + " |")
    lines += [""]

    lines += ["## Mismatch triage (test, record updated with predictions)", ""]
    tri = df[df["triage"] != ""]["triage"].value_counts()
    lines += ["| Triage | Claims |", "|---|---|"] + [f"| {k} | {v} |" for k, v in tri.items()] + [""]

    s = _score(fit)
    fit_mis = fit[fit["actual"] != fit["pred"]]
    lines += ["## In-sample fit (whole history, final rules and order)", "",
              f"Approved/denied right: {_pct(s['status_accuracy'])}; code right: {_pct(s['code_accuracy'])} "
              f"({len(fit_mis)} mismatches: " +
              ", ".join(f"{k or 'approved'} actual → {v}" for k, v in
                        fit_mis.groupby('actual')['pred'].agg(lambda x: x.replace('', 'approved').value_counts().to_dict()).items()) +
              ")", ""]
    return "\n".join(lines)
