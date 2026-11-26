"""History consistency check.

History and new claims share one timeline, so a history claim's known outcome
can tell us something about a new claim submitted before it. If a history
claim was paid, but the record says the units it needed had already been used
by new claims predicted as paid, then one of those new claims cannot have been
paid. If exactly one candidate explains it, we predict that claim as denied
with D99 (no rule explains it, so it's the unpredictable 'other' code) and
flag it for review. If several could explain it, we flag them all and change
nothing.
"""
import pandas as pd

STATE_CODES = {"D02": "auth", "D06": "day"}


def _link(claim, kind):
    if kind == "auth":
        return ("auth", claim["auth_id"])
    return ("day", claim["payer"], claim["patient_id"], claim["date_of_service"])


def infer(engine, claims, use_actual, max_rounds=10):
    """Return (forced, notes). forced: {claim_id: {"code": "D99", ...}};
    notes: {claim_id: text} for new claims the history casts doubt on."""
    forced, notes = {}, {}
    by_id = claims.set_index("claim_id", drop=False)
    for _ in range(max_rounds):
        res, _ = engine.run(claims, use_actual, forced=forced)
        res = res.set_index("claim_id")
        order = list(res.index)
        pos = {cid: i for i, cid in enumerate(order)}
        changed = False
        hist_paid = [cid for cid in order
                     if by_id.at[cid, "source"] == "history" and by_id.at[cid, "status"] == "paid"]
        for cid in hist_paid:
            v = res.at[cid, "violations"]
            for code, kind in STATE_CODES.items():
                if code not in v:
                    continue
                claim = by_id.loc[cid]
                link = _link(claim, kind)
                short = (claim["units"] - v[code].get("units_left", v[code].get("room_left", 0)))
                cands = [c for c in order[:pos[cid]]
                         if by_id.at[c, "source"] == "new" and res.at[c, "pred_status"] == "paid"
                         and c not in forced and _link(by_id.loc[c], kind) == link]
                enough = [c for c in cands if by_id.at[c, "units"] >= short]
                if len(enough) == 1:
                    c = enough[0]
                    forced[c] = {"code": "D99", "because": cid}
                    notes[c] = (f"History claim {cid} was later paid, which is only possible if this claim "
                                f"was not paid. No rule explains a denial, so the payer most likely used D99.")
                    changed = True
                else:
                    for c in cands:
                        notes.setdefault(c, f"History claim {cid} was paid later, which suggests one of "
                                            f"{len(cands)} earlier new claims on the same "
                                            f"{'authorization' if kind == 'auth' else 'patient-day'} was not paid.")
        if not changed:
            break
    return forced, notes
