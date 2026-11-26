"""Write outputs/wording_samples.md: one real example of every kind of advice
and warning the engine gives, for each payer, so a person can read and sign
off the wording (like the rules, it should be approved before real use).

    python3 -m engine.samples
"""
import re

import pandas as pd

from .clean import ROOT

OUT = ROOT / "outputs"
PAYER = {"PY01": "Northwind", "PY02": "Harbor", "PY03": "Summit"}
KIND = {"automatic": "Automatic fix", "human_units": "Person sets units", "human_choice": "Person decides",
        "action_needed": "Action needed", "write_off": "Write off"}


def _shape(text):
    """Group texts that differ only in IDs, numbers and dates."""
    return re.sub(r"\b(C|V|AUTH)\d+|\d+(\.\d+)?", "#", text)[:60]


def main():
    d = pd.read_csv(OUT / "predictions_detailed.csv", dtype=str, keep_default_na=False)
    items = []
    for r in d.to_dict("records"):
        for t in filter(None, r["fix_steps"].split(" | ")):
            kind, _, body = t.partition("] ")
            items.append(("Fix steps", KIND.get(kind.lstrip("["), kind), _shape(body), r["payer"], r["claim_id"], body))
        for t in filter(None, r["flags"].split(" | ")):
            items.append(("Flags", "Flag", _shape(t), r["payer"], r["claim_id"], t))
        if r["explanation_source"] != "llm":
            items.append(("Template explanations", r["status"], _shape(r["explanation"])[:30] + r["denial_code"],
                          r["payer"], r["claim_id"], r["explanation"]))
    x = pd.DataFrame(items, columns=["section", "kind", "shape", "payer", "claim", "text"])

    lines = ["# Wording samples for sign-off", "",
             "One real example of each kind of message, per payer. Read each one and check it is true and clear "
             "for that payer. Sign off here before real use: **Approved by:** ________  **Date:** ________", ""]
    for section in ["Fix steps", "Flags", "Template explanations"]:
        lines += [f"## {section}", ""]
        for (kind, shape), g in x[x["section"] == section].groupby(["kind", "shape"], sort=False):
            lines.append(f"**{kind}** ({len(g)} claims)")
            for payer, gg in g.groupby("payer"):
                e = gg.iloc[0]
                lines.append(f"- {PAYER[payer]} · {e['claim']}: {e['text']}")
            lines.append("")
    (OUT / "wording_samples.md").write_text("\n".join(lines))
    print(f"Wrote outputs/wording_samples.md ({x.groupby(['section', 'kind', 'shape']).ngroups} kinds of message).")


if __name__ == "__main__":
    main()
