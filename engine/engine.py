"""Step 3: the rules engine.

Every claim is checked against every rule, so we know all the rules it breaks,
not just the first. The reported code is the broken rule that comes first in
the precedence order.

Claims are processed on one timeline (submission date, then claim ID). A
running record tracks:
  - units used per authorization (paid claims only)       -> D02
  - paid units per patient per day for daily-max payers   -> D06
  - claims already submitted per patient/service/date/payer -> D05
A claim updates the record with its known outcome (history) or its predicted
outcome (new claims), chosen per claim by the `use_actual` flag.
"""
import copy
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd

CONFIG = Path(__file__).resolve().parent / "config"


def load_rules():
    with open(CONFIG / "rules.json") as f:
        return json.load(f)["rules"]


def load_precedence():
    with open(CONFIG / "precedence.json") as f:
        return json.load(f)


def units_supported(minutes, rounding):
    if minutes is None:
        return 0
    full = int(minutes // 15)
    if rounding == "eight_minute":
        return full + (1 if minutes - full * 15 >= 8 else 0)
    return full


class RunningRecord:
    def __init__(self):
        self.auth_used = defaultdict(int)       # auth_id -> paid units
        self.daily_paid = defaultdict(dict)     # (payer, patient, date) -> {service: paid units}
        self.seen = defaultdict(list)           # (patient, service, date, payer) -> [(claim_id, paid)]

    def copy(self):
        return copy.deepcopy(self)


class Engine:
    def __init__(self, data, rules=None, precedence=None):
        self.rules = rules if rules is not None else load_rules()
        prec = precedence if precedence is not None else load_precedence()
        self.order = prec["order"]
        self.payer_orders = prec.get("payer_orders", {})
        self.uncertain = {k: set(v) for k, v in prec.get("uncertain_pairs", {}).items()}

        evv = data["evv"]
        verified = evv[evv["verification_status"] == "verified"]
        self.verified_minutes = (
            verified.groupby(["patient_id", "service_code", "visit_date"])["minutes"].sum().to_dict()
        )
        # Unverified visits, kept for fix suggestions (e.g. 'wait for pending edit').
        other = evv[evv["verification_status"] != "verified"]
        self.unverified = defaultdict(list)
        for r in other.itertuples():
            self.unverified[(r.patient_id, r.service_code, r.visit_date)].append(
                (r.visit_id, r.verification_status, r.minutes))

        self.auths = data["auths"].set_index("auth_id").to_dict("index")
        self.auths_by_key = defaultdict(list)
        for a in data["auths"].itertuples():
            self.auths_by_key[(a.patient_id, a.payer_id, a.service_code)].append(a.auth_id)

    # ---- rule helpers -------------------------------------------------------
    def _active(self, rule, claim):
        if claim["payer"] not in rule["payers"]:
            return False
        dos = claim["date_of_service"]
        if rule["from"] and dos < pd.Timestamp(rule["from"]):
            return False
        if rule["to"] and dos > pd.Timestamp(rule["to"]):
            return False
        return True

    def auth_problem(self, claim, auth_id=None):
        """Return None if the authorization is valid for the claim, else a reason."""
        auth_id = claim["auth_id"] if auth_id is None else auth_id
        a = self.auths.get(auth_id)
        if a is None:
            return "authorization not found"
        if a["patient_id"] != claim["patient_id"]:
            return f"authorization is for patient {a['patient_id']}"
        if a["payer_id"] != claim["payer"]:
            return f"authorization is for payer {a['payer_id']}"
        if a["service_code"] != claim["service_code"]:
            return f"authorization is for service {a['service_code']}"
        if not (a["start_date"] <= claim["date_of_service"] <= a["end_date"]):
            return (f"authorization covers {a['start_date'].date()} to {a['end_date'].date()}, "
                    f"not {claim['date_of_service'].date()}")
        return None

    def expected_modifier(self, claim, params):
        weekend = claim["date_of_service"].dayofweek >= 5
        return params["weekend"] if weekend else params["weekday"]

    # ---- checks -------------------------------------------------------------
    def check(self, claim, record):
        """Return {code: evidence} for every rule the claim breaks."""
        found = {}
        dos = claim["date_of_service"]
        evv_key = (claim["patient_id"], claim["service_code"], dos)
        minutes = self.verified_minutes.get(evv_key)

        for rule in self.rules:
            if not self._active(rule, claim):
                continue
            t, code, p = rule["type"], rule["code"], rule.get("params", {})
            ev = None

            if t == "duplicate":
                prior = record.seen.get((claim["patient_id"], claim["service_code"], dos, claim["payer"]), [])
                if claim["frequency_code"] == "1" and prior:
                    ev = {"earlier_claims": [c for c, _ in prior],
                          "earlier_paid": [paid for _, paid in prior]}

            elif t == "timely_filing":
                lag = (claim["submitted_date"] - dos).days
                if lag > p["days"]:
                    ev = {"days_after_service": lag, "limit_days": p["days"],
                          "deadline": (dos + pd.Timedelta(days=p["days"])).date().isoformat()}

            elif t == "auth_missing":
                if not claim["auth_id"]:
                    ev = {}

            elif t == "auth_valid":
                if claim["auth_id"]:
                    problem = self.auth_problem(claim)
                    if problem:
                        ev = {"auth_id": claim["auth_id"], "problem": problem}

            elif t == "modifier":
                if claim["service_code"] == p["service"]:
                    want = self.expected_modifier(claim, p)
                    if claim["modifier"] != want:
                        ev = {"modifier": claim["modifier"] or "(none)", "expected": want,
                              "weekend": bool(dos.dayofweek >= 5)}

            elif t == "evv_required":
                if minutes is None:
                    ev = {"unverified_visits": self.unverified.get(evv_key, [])}

            elif t == "evv_units":
                if minutes is not None:
                    allowed = units_supported(minutes, p["rounding"])
                    if claim["units"] > allowed:
                        ev = {"verified_minutes": minutes, "units_supported": allowed,
                              "rounding": p["rounding"]}

            elif t == "whole_hours":
                if claim["units"] % p["multiple"] != 0:
                    ev = {"units": claim["units"], "multiple": p["multiple"], "alt_code": p.get("alt_code")}

            elif t == "daily_max":
                day = record.daily_paid[(claim["payer"], claim["patient_id"], dos)]
                already = sum(u for svc, u in day.items()
                              if p.get("count_same_service", True) or svc != claim["service_code"])
                if already + claim["units"] > p["max_units"]:
                    ev = {"already_paid_today": already, "max_units": p["max_units"],
                          "room_left": max(0, p["max_units"] - already)}

            elif t == "auth_balance":
                if claim["auth_id"] and self.auth_problem(claim) is None:
                    a = self.auths[claim["auth_id"]]
                    left = a["units_authorized"] - record.auth_used[claim["auth_id"]]
                    if claim["units"] > left:
                        ev = {"auth_id": claim["auth_id"], "units_authorized": a["units_authorized"],
                              "units_left": left}

            if ev is not None:
                ev["rule_id"] = rule["id"]
                found.setdefault(code, ev)
        return found

    def order_for(self, payer):
        return self.payer_orders.get(payer, self.order)

    def pick_code(self, violations, payer):
        if not violations:
            return ""
        order = self.order_for(payer)
        return min(violations, key=lambda c: order.index(c) if c in order else len(order))

    def uncertain_ranking(self, violations, code, payer):
        """Other broken rules whose ranking against `code` has little history behind it."""
        weak = self.uncertain.get(payer, set())
        return [o for o in violations if o != code and f"{code}>{o}" in weak]

    def apply(self, claim, paid, record):
        """Update the running record with a claim's outcome."""
        record.seen[(claim["patient_id"], claim["service_code"], claim["date_of_service"],
                     claim["payer"])].append((claim["claim_id"], paid))
        if paid:
            if claim["auth_id"]:
                record.auth_used[claim["auth_id"]] += claim["units"]
            day = record.daily_paid[(claim["payer"], claim["patient_id"], claim["date_of_service"])]
            day[claim["service_code"]] = day.get(claim["service_code"], 0) + claim["units"]

    def margins(self, claim, record):
        """How close the claim is to each limit, whether or not it breaks it.
        Positive = room to spare; 0 = exactly at the limit; negative = over."""
        out = {}
        dos = claim["date_of_service"]
        for rule in self.rules:
            if not self._active(rule, claim):
                continue
            t, p = rule["type"], rule.get("params", {})
            if t == "timely_filing":
                out["filing_days_spare"] = p["days"] - (claim["submitted_date"] - dos).days
            elif t == "evv_units":
                minutes = self.verified_minutes.get((claim["patient_id"], claim["service_code"], dos))
                if minutes is not None:
                    # minutes needed to support the billed units under this rounding
                    need = claim["units"] * 15 - (7 if p["rounding"] == "eight_minute" else 0)
                    out["evv_minutes_spare"] = minutes - need
            elif t == "daily_max":
                day = record.daily_paid[(claim["payer"], claim["patient_id"], dos)]
                already = sum(u for svc, u in day.items()
                              if p.get("count_same_service", True) or svc != claim["service_code"])
                out["daily_units_spare"] = p["max_units"] - already - claim["units"]
            elif t == "auth_balance":
                a = self.auths.get(claim["auth_id"])
                if a is not None and self.auth_problem(claim) is None:
                    out["auth_units_spare"] = a["units_authorized"] - record.auth_used[claim["auth_id"]] - claim["units"]
        return out

    def decide(self, claim, record, forced=None):
        violations = self.check(claim, record)
        if forced and claim["claim_id"] in forced:
            code = forced[claim["claim_id"]]["code"]
        else:
            code = self.pick_code(violations, claim["payer"])
        return violations, code

    def run(self, claims, use_actual, record=None, forced=None):
        """Process claims on one timeline.

        use_actual: list aligned to `claims`; True means update the record with
        the claim's known status, False means its prediction.
        forced: {claim_id: {"code": ...}} predictions fixed by an earlier step
        (the history consistency check).
        Returns (results DataFrame, final record).
        """
        record = record or RunningRecord()
        claims = claims.assign(_use_actual=list(use_actual))
        claims = claims.sort_values(["submitted_date", "claim_id"], kind="mergesort")
        rows = []
        for claim in claims.to_dict("records"):
            violations, code = self.decide(claim, record, forced)
            predicted_paid = code == ""
            paid = (claim.get("status") == "paid") if claim["_use_actual"] else predicted_paid
            rows.append({
                "claim_id": claim["claim_id"],
                "pred_status": "paid" if predicted_paid else "denied",
                "pred_code": code,
                "violations": violations,
                "margins": self.margins(claim, record),
                "uncertain_vs": self.uncertain_ranking(violations, code, claim["payer"]) if code else [],
            })
            self.apply(claim, paid, record)
        return pd.DataFrame(rows), record
