"""Step 6: suggest fixes for new claims likely to be denied.

Every broken rule gets a step, not just the reported one. Step types:
  automatic       no change in amount: modifier, authorization number, duplicate -> corrected claim
  human_units     D09/D10: a person sets the units; we show the safe maximum
  human_choice    D02/D06: bill the safe maximum now, or hold / don't submit (a person decides)
  action_needed   something outside the claim: visit record, new authorization, date check, deadline
  write_off       can't be billed: duplicate of a paid claim, no visit at all
Fixes never raise units or invent evidence. One safe maximum (visit time, authorization
balance, daily limit, whole hours) is used by every step, so steps never disagree.

Outcomes of other claims in this batch are predictions, and the wording says so.
Automatic fixes are applied to a copy of the claims and the whole timeline is re-run
on a fresh record; if a claim is still likely to be denied, the remaining problem gets
its own step, and knock-on effects on other claims are listed.
"""
import pandas as pd

ORDER = ["automatic", "human_units", "human_choice", "action_needed", "write_off"]
AFTER = "after claims that are paid or likely to be approved"


def _auth_candidates(engine, claim):
    out = []
    for aid in engine.auths_by_key.get((claim["patient_id"], claim["payer"], claim["service_code"]), []):
        if engine.auth_problem(claim, aid) is None:
            out.append(aid)
    return out


def _whole_hours_rule(engine, claim):
    for r in engine.rules:
        if r["type"] == "whole_hours" and engine._active(r, claim):
            return r["params"]["multiple"]
    return None


def deadline_note(engine, claim):
    """'filing deadline <date>' for payers with a limit, else say there is none."""
    for r in engine.rules:
        if r["type"] == "timely_filing" and engine._active(r, claim):
            due = (claim["date_of_service"] + pd.Timedelta(days=r["params"]["days"])).date().isoformat()
            return f"filing deadline {due}"
    return "this payer has no filing deadline"


def safe_max(engine, claim, v):
    """The most units that can be billed without breaking any limit, and the reasons."""
    cap, reasons = claim["units"], []
    if "D09" in v:
        cap = min(cap, v["D09"]["units_supported"])
        reasons.append(f"verified time ({v['D09']['verified_minutes']:.0f} min) supports {v['D09']['units_supported']} units")
    if "D06" in v:
        cap = min(cap, v["D06"]["room_left"])
        reasons.append(f"{v['D06']['room_left']} units left under Harbor's daily limit")
    if "D02" in v:
        left = max(0, v["D02"]["units_left"])
        cap = min(cap, left)
        reasons.append(f"{left} units left on authorization {v['D02']['auth_id']}")
    mult = _whole_hours_rule(engine, claim)
    if mult and cap % mult:
        cap -= cap % mult
        reasons.append(f"Summit's whole-hours rule needs a multiple of {mult}")
    return int(cap), reasons


def _nearby_visit(engine, claim):
    """A verified visit for the same patient and service one day either side, if any."""
    for days in (-1, 1):
        day = claim["date_of_service"] + pd.Timedelta(days=days)
        minutes = engine.verified_minutes.get((claim["patient_id"], claim["service_code"], day))
        if minutes:
            return day.date().isoformat(), minutes
    return None


def plan(engine, claim, violations, history_ids):
    """Return a list of fix steps and the auto-fixed claim (or None).
    history_ids: IDs of past claims (real outcomes); any other claim is in this batch (predicted)."""
    steps, fixed = [], dict(claim)
    changed = False
    v = violations
    due = deadline_note(engine, claim)

    for code in ["D04", "D07", "D08", "D05"]:
        if code not in v:
            continue
        ev = v[code]
        if code == "D04":
            fixed["modifier"] = ev["expected"]
            steps.append({"code": code, "type": "automatic",
                          "text": f"Set modifier to {ev['expected']} (was {ev['modifier']})."})
            changed = True
        elif code in ("D07", "D08"):
            cands = _auth_candidates(engine, claim)
            if len(cands) == 1:
                fixed["auth_id"] = cands[0]
                steps.append({"code": code, "type": "automatic",
                              "text": f"Use authorization {cands[0]}, which covers this patient, service and date."})
                changed = True
            elif len(cands) > 1:
                steps.append({"code": code, "type": "action_needed",
                              "text": f"Several authorizations could apply ({', '.join(cands)}); a person must pick one."})
            else:
                steps.append({"code": code, "type": "action_needed",
                              "text": "No authorization covers this patient, service and date; request one from the payer."})
        elif code == "D05":
            prior = list(zip(ev["earlier_claims"], ev["earlier_paid"]))
            past_paid = [c for c, paid in prior if paid and c in history_ids]
            batch_paid = [c for c, paid in prior if paid and c not in history_ids]
            past_denied = [c for c, paid in prior if not paid and c in history_ids]
            batch_denied = [c for c, paid in prior if not paid and c not in history_ids]
            if past_paid:
                steps.append({"code": code, "type": "write_off",
                              "text": f"Claim {past_paid[0]} for the same service and date was already paid; do not submit."})
            elif batch_paid:
                steps.append({"code": code, "type": "action_needed",
                              "text": f"Claim {batch_paid[0]}, also not yet sent and likely to be approved, is for the same "
                                      f"service and date. Send only one of them."})
            elif past_denied:
                fixed["frequency_code"] = "7"
                fixed["original_claim_id"] = past_denied[-1]
                steps.append({"code": code, "type": "automatic",
                              "text": f"Earlier claim {past_denied[-1]} was denied: send this as a corrected claim "
                                      f"(frequency 7, original claim {past_denied[-1]}) instead of a new one."})
                changed = True
            elif batch_denied:
                steps.append({"code": code, "type": "action_needed",
                              "text": f"Claim {batch_denied[0]}, also not yet sent and likely to be denied, is for the same "
                                      f"service and date. Fix and send only one of them; a second would be a duplicate."})

    if "D01" in v:
        visits = v["D01"]["unverified_visits"]
        pending = [x for x in visits if x[1] == "manual_edit_pending"]
        rejected = [x for x in visits if x[1] == "rejected"]
        nearby = _nearby_visit(engine, claim)
        if pending:
            steps.append({"code": "D01", "type": "action_needed",
                          "text": f"Visit {pending[0][0]} ({pending[0][2]:.0f} min) is waiting for the aggregator to accept a "
                                  f"manual edit; submit once it is verified ({due})."})
        elif rejected:
            steps.append({"code": "D01", "type": "action_needed",
                          "text": f"Visit {rejected[0][0]} was rejected; correct and re-verify the visit record, then submit ({due})."})
        elif nearby:
            steps.append({"code": "D01", "type": "action_needed",
                          "text": f"No verified visit on {claim['date_of_service'].date().isoformat()}, but there is one on "
                                  f"{nearby[0]} ({nearby[1]:.0f} min). Check the date of service before writing this claim off."})
        else:
            steps.append({"code": "D01", "type": "write_off",
                          "text": "No visit record exists for this patient, service and date; the claim cannot be billed."})

    cap, reasons = safe_max(engine, claim, v)
    rate = claim["billed_amount"] / claim["units"] if claim["units"] else 0
    why = "; ".join(reasons)
    limit_hit = [c for c in ("D02", "D06") if c in v]
    if limit_hit:
        code = limit_hit[0]
        if cap > 0:
            hold = (f"or hold the claim until a new authorization is issued ({due})" if code == "D02"
                    else "or don't submit (units above the limit can't be paid for this day)")
            steps.append({"code": code, "type": "human_choice", "units_left": cap,
                          "text": f"The most that can be billed now is {cap} units ({why}; counted {AFTER}). "
                                  f"A person decides: bill {cap} units now, {hold}. Billed {claim['units']}. "
                                  f"At {cap} units the claim would be ${rate * cap:.2f}."})
        elif code == "D02":
            steps.append({"code": code, "type": "action_needed", "units_left": 0,
                          "text": f"Nothing can be billed on authorization {v['D02']['auth_id']} now ({why}; counted {AFTER}). "
                                  f"Hold the claim until a new authorization is issued ({due})."})
        else:
            steps.append({"code": code, "type": "write_off", "units_left": 0,
                          "text": f"Harbor's {v['D06']['max_units']}-unit daily limit for this patient and day is already "
                                  f"used ({why}; counted {AFTER}), so this claim is unlikely to be paid. "
                                  f"Don't submit it unless one of those other claims isn't sent."})
    elif "D09" in v or "D10" in v:
        code = "D09" if "D09" in v else "D10"
        if cap > 0:
            steps.append({"code": code, "type": "human_units", "max_units": cap,
                          "text": f"A person must set the units: at most {cap} ({why}). Billed {claim['units']}. "
                                  f"At {cap} units the claim would be ${rate * cap:.2f}."})
        else:
            steps.append({"code": code, "type": "write_off", "max_units": 0,
                          "text": f"No units can be billed ({why}), so this claim can't be paid as it stands."})

    if "D03" in v:
        ev = v["D03"]
        # There is no 'today' in the data, so whether the deadline has passed is for a person to judge.
        steps.append({"code": "D03", "type": "action_needed",
                      "text": f"Planned submission is {ev['days_after_service']} days after service; the limit is "
                              f"{ev['limit_days']} (deadline {ev['deadline']}). Submit by the deadline if it hasn't passed; "
                              f"otherwise write it off."})

    return steps, (fixed if changed else None)


def suggest(engine, allc, use_actual, base, forced, history_by_id):
    """base: results of the as-submitted run. Returns (fix table, knock-on table)."""
    history_ids = set(history_by_id.index)
    base = base.set_index("claim_id")
    new = allc[allc["source"] == "new"]
    fix_rows, fixed_claims = [], {}
    for claim in new.to_dict("records"):
        r = base.loc[claim["claim_id"]]
        if r["pred_status"] == "paid" and claim["frequency_code"] != "7":
            continue
        steps, fixed = plan(engine, claim, r["violations"], history_ids)
        if fixed:
            fixed_claims[claim["claim_id"]] = fixed
        fix_rows.append({"claim_id": claim["claim_id"], "steps": steps, "auto_fixed": fixed})

    # Re-run the timeline with automatic fixes applied, on a fresh record.
    patched = allc.copy()
    if fixed_claims:
        idx = patched.index[patched["claim_id"].isin(fixed_claims)]
        for i in idx:
            for k, val in fixed_claims[patched.at[i, "claim_id"]].items():
                if k in patched.columns:
                    patched.at[i, k] = val
    after, _ = engine.run(patched, use_actual, forced=forced)
    after = after.set_index("claim_id")

    patched_by_id = patched.set_index("claim_id", drop=False)
    for row in fix_rows:
        a = after.loc[row["claim_id"]]
        row["after_auto_status"] = a["pred_status"]
        row["after_auto_code"] = a["pred_code"]
        if row["auto_fixed"] and a["pred_status"] == "denied":
            # The automatic fix wasn't enough: add a step for what is still wrong.
            have = {s["code"] for s in row["steps"]}
            more, _ = plan(engine, patched_by_id.loc[row["claim_id"]].to_dict(), a["violations"], history_ids)
            row["steps"] += [s for s in more if s["code"] not in have and s["type"] != "automatic"]
        row["fix_type"] = min((s["type"] for s in row["steps"]), key=ORDER.index) if row["steps"] else ""
        # The step that decides what a reviewer must do is the hardest one.
        row["review_type"] = max((s["type"] for s in row["steps"]), key=ORDER.index) if row["steps"] else ""

    # Knock-on: other new claims whose prediction changes once the fixes are applied.
    new_ids = set(new["claim_id"])
    knock = []
    for cid in new_ids - set(fixed_claims):
        b, a = base.loc[cid], after.loc[cid]
        if b["pred_code"] != a["pred_code"]:
            knock.append({"claim_id": cid, "before": b["pred_code"] or "paid", "after": a["pred_code"] or "paid"})
    return pd.DataFrame(fix_rows), pd.DataFrame(knock, columns=["claim_id", "before", "after"])
