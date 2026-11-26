"""Step 1: load and clean the raw files.

Cleaning rules live in config/cleaning.json. Raw values are kept in `raw_*`
columns so every change can be traced. Problems found are returned as a list of
issue rows instead of being silently fixed.
"""
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(__file__).resolve().parent / "config"


def load_cleaning_rules():
    with open(CONFIG / "cleaning.json") as f:
        return json.load(f)


def _parse_date(value, formats):
    """Return (date, format_used). None if the value can't be read."""
    if pd.isna(value):
        return None, None
    s = str(value).strip()
    for fmt in formats:
        try:
            return datetime.strptime(s, fmt).date(), fmt
        except ValueError:
            pass
    return None, None


def _clean_text(series):
    out = series.astype("string").str.strip().str.upper()
    return out.replace("", pd.NA)


def clean_claims(df, source, rules, issues):
    df = df.copy()
    df["source"] = source
    formats = rules["date_formats"]
    aliases = rules["payer_aliases"]

    for col in ["payer", "service_code", "modifier", "date_of_service", "submitted_date"]:
        df["raw_" + col] = df[col]

    payer_key = df["payer"].astype(str).str.strip().str.upper()
    df["payer"] = payer_key.map(aliases)
    for cid, raw in df.loc[df["payer"].isna(), ["claim_id", "raw_payer"]].values:
        issues.append({"claim_id": cid, "issue": "unknown payer name", "value": raw})

    for col in rules["text_fields_strip_upper"]:
        if col in df:
            df[col] = _clean_text(df[col])
    df["modifier"] = df["modifier"].fillna("")
    df["auth_id"] = df["auth_id"].fillna("")
    df["original_claim_id"] = df["original_claim_id"].astype("string").str.strip().fillna("")
    df["frequency_code"] = df["frequency_code"].astype(str).str.strip()

    for col in ["date_of_service", "submitted_date"]:
        parsed = df[col].map(lambda v: _parse_date(v, formats))
        df[col] = pd.to_datetime(parsed.map(lambda p: p[0]))
        df[col + "_fmt"] = parsed.map(lambda p: p[1])
        for cid, raw in df.loc[df[col].isna(), ["claim_id", "raw_" + col]].values:
            issues.append({"claim_id": cid, "issue": f"unreadable {col}", "value": raw})

    # A slash date could be day/month. Report the ones where the US reading
    # puts submission before the date of service (the other reading may be right).
    bad_order = df["submitted_date"] < df["date_of_service"]
    for cid in df.loc[bad_order, "claim_id"]:
        issues.append({"claim_id": cid, "issue": "submitted before date of service", "value": ""})

    df["units"] = pd.to_numeric(df["units"]).astype(int)
    df["billed_amount"] = pd.to_numeric(df["billed_amount"])
    if "paid_amount" in df:
        df["paid_amount"] = pd.to_numeric(df["paid_amount"])
        df["denial_code"] = df["denial_code"].fillna("")
        df["remark"] = df["remark"].fillna("")
        df["status"] = df["status"].str.strip().str.lower()
    return df


def load_all():
    """Return dict of cleaned tables plus a DataFrame of data issues."""
    rules = load_cleaning_rules()
    issues = []

    hist_raw = pd.read_csv(ROOT / "claims_history.csv", dtype=str)
    n_before = len(hist_raw)
    hist_raw = hist_raw.drop_duplicates()
    dropped = n_before - len(hist_raw)
    if dropped:
        issues.append({"claim_id": "", "issue": "exact repeated rows dropped from history", "value": str(dropped)})
    dup_ids = hist_raw["claim_id"][hist_raw["claim_id"].duplicated()]
    for cid in dup_ids:
        issues.append({"claim_id": cid, "issue": "claim_id appears twice with different values", "value": ""})

    history = clean_claims(hist_raw, "history", rules, issues)
    to_check = clean_claims(pd.read_csv(ROOT / "claims_to_check.csv", dtype=str), "new", rules, issues)

    auths = pd.read_csv(ROOT / "authorizations.csv", dtype=str)
    for col in ["auth_id", "patient_id", "payer_id", "service_code"]:
        auths[col] = _clean_text(auths[col])
    auths["start_date"] = pd.to_datetime(auths["start_date"])
    auths["end_date"] = pd.to_datetime(auths["end_date"])
    auths["units_authorized"] = pd.to_numeric(auths["units_authorized"]).astype(int)

    evv = pd.read_csv(ROOT / "evv_visits.csv", dtype=str)
    for col in ["patient_id", "service_code", "verification_status"]:
        evv[col] = _clean_text(evv[col])
    evv["verification_status"] = evv["verification_status"].str.lower()
    evv["clock_in"] = pd.to_datetime(evv["clock_in"])
    evv["clock_out"] = pd.to_datetime(evv["clock_out"])
    evv["minutes"] = (evv["clock_out"] - evv["clock_in"]).dt.total_seconds() / 60
    # A visit belongs to the day the caregiver clocked in.
    evv["visit_date"] = evv["clock_in"].dt.normalize()
    for vid in evv.loc[evv["minutes"] <= 0, "visit_id"]:
        issues.append({"claim_id": "", "issue": "EVV visit with no positive duration", "value": vid})

    return {
        "history": history,
        "to_check": to_check,
        "auths": auths,
        "evv": evv,
        "issues": pd.DataFrame(issues, columns=["claim_id", "issue", "value"]),
    }


if __name__ == "__main__":
    data = load_all()
    for name in ["history", "to_check", "auths", "evv"]:
        print(name, len(data[name]))
    print(data["issues"]["issue"].value_counts().to_string())
