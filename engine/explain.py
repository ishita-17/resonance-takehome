"""Step 7: plain-English explanations.

The engine's structured facts are the only input. The LLM writes the wording;
it never chooses the decision or the code. Every number in its text must
appear in the facts, otherwise the fixed template is used instead. Claims
likely to be approved get a one-line template; Claude is only called for claims likely to be denied.
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor

MODEL = "claude-opus-5-5"

CODE_MEANING = {
    "D01": "no verified EVV visit for the date of service",
    "D02": "units exceed the authorization's remaining units",
    "D03": "claim received after the payer's timely filing limit",
    "D04": "missing or invalid modifier",
    "D05": "duplicate claim",
    "D06": "daily unit maximum exceeded",
    "D07": "prior authorization number missing",
    "D08": "authorization not valid for this patient, service or date of service",
    "D09": "billed units exceed the EVV-verified time",
    "D10": "payer contract-specific denial",
    "D99": "other / referred for manual review",
}
PAYER_NAME = {"PY01": "Northwind", "PY02": "Harbor", "PY03": "Summit"}

SYSTEM = """You write short explanations of predicted insurance claim outcomes for a home care agency's billing coordinator.

You receive one claim's facts as JSON, produced by a rules engine. Write 2 to 4 plain sentences that say:
- whether the claim is likely to be approved or likely to be denied, and the denial code if any, with the reason in everyday words;
- the evidence behind it (for example visit minutes, units left, deadline);
- any other problem the claim also has, any alternative code the payer might use instead, and any review flag;
- what to do next, using the suggested fix steps exactly as given;
- if "limits_checked" is given, how much room the claim has (for example, days left before the filing deadline).

Rules:
- Use only facts in the JSON. Do not add numbers, dates, codes, amounts or claim IDs that are not in it.
- This is a prediction, not a decision. Always say the claim is "likely to be approved" or "likely to be denied"; never state the outcome as certain (do not write "will be paid", "will pay", "will deny" or "will be denied").
- Never change the decision or the code, and never recommend raising units or creating visit records.
- No headings, bullet points or preamble. Output only the explanation."""


LIMIT_NAMES = {
    "filing_days_spare": "days left before the filing deadline",
    "evv_minutes_spare": "verified visit minutes beyond what the billed units need",
    "auth_units_spare": "authorization units left after this claim",
    "daily_units_spare": "units left under Harbor's daily limit after this claim",
}


def facts_for(row, margins=None):
    """row: dict from the detailed results. Returns the facts the explainer may use."""
    f = {
        "claim_id": row["claim_id"],
        "payer": PAYER_NAME.get(row["payer"], row["payer"]),
        "service_code": row["service_code"],
        "date_of_service": row["date_of_service"],
        "units_billed": row["units"],
        "billed_amount": row["billed_amount"],
        "predicted_status": row["status"],
        "predicted_code": row["denial_code"] or None,
        "code_meaning": CODE_MEANING.get(row["denial_code"]),
        "rule": row.get("rule_text"),
        "rule_source": row.get("rule_source"),
        "evidence": row.get("evidence") or {},
        "other_rules_broken": [{"code": c, "meaning": CODE_MEANING[c]} for c in row.get("other_codes", [])],
        "alternative_code": row.get("alt_code_note"),
        "review_flags": row.get("flags", []),
        "fix_steps": [s["text"] for s in row.get("fix_steps", [])],
        "outcome_after_automatic_fixes": row.get("after_auto_fix"),
    }
    if margins:
        f["limits_checked"] = {LIMIT_NAMES[k]: (int(v) if float(v).is_integer() else v)
                               for k, v in margins.items() if k in LIMIT_NAMES}
    return {k: v for k, v in f.items() if v not in (None, [], {}, "")}


def template(f):
    payer = f["payer"]
    if f["predicted_status"] == "likely to be approved":
        parts = [f"This claim is likely to be approved by {payer}; it meets every rule we check."]
    else:
        code = f["predicted_code"]
        parts = [f"This claim is likely to be denied by {payer} with {code} ({f.get('code_meaning', 'other')})."]
        if f.get("rule"):
            parts.append(f"Rule: {f['rule']} (source: {f.get('rule_source')}).")
        if f.get("evidence"):
            ev = ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in f["evidence"].items())
            parts.append(f"Evidence: {ev}.")
    if f.get("other_rules_broken"):
        parts.append("It also breaks: " + ", ".join(f"{o['code']} ({o['meaning']})" for o in f["other_rules_broken"]) + ".")
    if f.get("alternative_code"):
        parts.append(f["alternative_code"])
    for flag in f.get("review_flags", []):
        parts.append(f"Review flag: {flag}")
    if f.get("fix_steps"):
        parts.append("Next steps: " + " ".join(f["fix_steps"]))
    return " ".join(parts)


_NUM = re.compile(r"\d+(?:\.\d+)?")


def _numbers(text):
    return {float(x) for x in _NUM.findall(text)}


def numbers_ok(text, facts):
    """Every number in the text must appear somewhere in the facts."""
    allowed = _numbers(json.dumps(facts, default=str))
    return all(n in allowed for n in _numbers(text))


def _llm_one(client, f):
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=4000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low"},
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(f, default=str, indent=1)}],
    )
    if response.stop_reason == "refusal":
        return None, "refused"
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        return None, "empty"
    if not numbers_ok(text, f):
        return None, "number check failed"
    return text, "llm"


NO_CLAUDE_NOTE = ("Without Claude, explanations for likely denials are fixed templates: accurate, "
                  "but long and hard to read.")


def claude_status():
    """Return None if Claude can be used, else a short reason why not. Makes no API call."""
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return "the `anthropic` library is not installed (pip install anthropic)"
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
        return "no API key is set (export ANTHROPIC_API_KEY=your-key)"
    return None


def explain_one(facts):
    """Ask Claude for one claim, on request. Returns (text, None) or (None, reason)."""
    problem = claude_status()
    if problem:
        return None, f"Claude can't be used: {problem}."
    import anthropic
    try:
        text, src = _llm_one(anthropic.Anthropic(), facts)
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        return None, "Claude rejected the API key."
    except anthropic.APIStatusError as e:
        return None, f"Claude returned an error ({e.status_code}). Try again."
    except anthropic.APIConnectionError:
        return None, "Couldn't reach Claude. Check the internet connection."
    if text is None:
        return None, {"refused": "Claude declined to answer.", "empty": "Claude returned no text.",
                      "number check failed": "Claude's answer used a number that isn't in the facts, "
                                             "so it was discarded. Try again."}.get(src, src)
    return text, None


def explain_all(rows, use_claude=True, workers=8):
    """rows: list of detailed-result dicts. Returns list of (explanation, source).
    With use_claude, Claude explains every claim likely to be denied; everything
    else (and everything when use_claude is False) gets a template."""
    facts = [facts_for(r) for r in rows]
    needs_llm = [i for i, r in enumerate(rows) if r["status"] == "likely to be denied"]
    out = [(template(f), "template") for f in facts]
    if not needs_llm:
        return out
    if not use_claude:
        for i in needs_llm:
            out[i] = (out[i][0], "template (run without Claude)")
        return out

    import anthropic
    client = anthropic.Anthropic()

    def work(i):
        try:
            text, src = _llm_one(client, facts[i])
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
            return i, None, "Claude rejected the API key"
        except anthropic.APIStatusError as e:
            return i, None, f"api error {e.status_code}"
        except anthropic.APIConnectionError:
            return i, None, "connection error"
        except TypeError:  # raised by the SDK when no credentials are set
            return i, None, "no API key"
        return i, text, src

    # Try one claim first, so a bad key doesn't trigger a call for every claim.
    first = work(needs_llm[0])
    results = [first]
    if first[2] in ("Claude rejected the API key", "no API key"):
        print(f"WARNING: {first[2]}. No further Claude calls were made. {NO_CLAUDE_NOTE}")
        results += [(i, None, first[2]) for i in needs_llm[1:]]
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results += list(pool.map(work, needs_llm[1:]))
    for i, text, src in results:
        out[i] = (text, "llm") if text else (out[i][0], f"template ({src})")

    fallbacks = [out[i][1] for i in needs_llm if out[i][1] != "llm"]
    if fallbacks:
        reasons = ", ".join(sorted(set(fallbacks)))
        print(f"WARNING: {len(fallbacks)} of {len(needs_llm)} likely denials got template explanations "
              f"instead of Claude's ({reasons}).")
    return out
