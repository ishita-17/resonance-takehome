"""Step 2b: work out which code the payer reports when a claim breaks several rules.

For every history claim that breaks two or more rules, count which code the
payer reported. Each pair of codes gets a win/loss count; the order is built by
repeatedly taking the code that no remaining code beats.

Claims the payer reported as D99 with an 'amendment 3' remark are counted as
D10 here (the remark shows the real reason). Other D99s are left out.
"""
import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path

CONFIG = Path(__file__).resolve().parent / "config"
AMENDMENT_HINT = "amendment 3"


def reported_reason(row):
    code = row["denial_code"]
    if code == "D99" and AMENDMENT_HINT in row["remark"].lower():
        return "D10"
    return code


def pairwise(results):
    """results: rows with 'violations' (dict) and 'reported' (code). Returns wins[(a,b)] = times a beat b."""
    wins = defaultdict(int)
    for v, rep in zip(results["violations"], results["reported"]):
        if len(v) < 2 or rep not in v:
            continue
        for other in v:
            if other != rep:
                wins[(rep, other)] += 1
    return wins


def build_order(wins, codes, fallback):
    """Order codes so each comes before the codes it beats. Ties and unseen pairs
    fall back to the position in `fallback`. Returns (order, conflicts, pair_table)."""
    remaining = list(codes)
    order = []
    conflicts = []
    while remaining:
        def beaten_by(c):
            return [o for o in remaining if o != c and wins[(o, c)] > wins[(c, o)]]
        free = [c for c in remaining if not beaten_by(c)]
        if not free:  # a loop: take the code with the best net record, note the conflict
            score = {c: sum(wins[(c, o)] - wins[(o, c)] for o in remaining if o != c) for c in remaining}
            pick = max(remaining, key=lambda c: (score[c], -fallback.index(c)))
            conflicts.append({"loop_among": sorted(remaining), "picked": pick})
        else:
            pick = min(free, key=fallback.index)
        order.append(pick)
        remaining.remove(pick)

    table = []
    for a, b in combinations(codes, 2):
        ab, ba = wins[(a, b)], wins[(b, a)]
        if ab or ba:
            table.append({"pair": f"{a} vs {b}", f"{a}_reported": ab, f"{b}_reported": ba,
                          "examples": ab + ba, "one_sided": ab == 0 or ba == 0})
    return order, conflicts, table


def uncertain_pairs(wins, order, min_examples=3):
    """Pairs that the order relies on but that have fewer than `min_examples`
    one-sided examples. A prediction whose code depends on one is flagged."""
    weak = set()
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            if wins[(a, b)] < min_examples or wins[(b, a)] > 0:
                weak.add((a, b))
    return weak


def contradictions(order, wins, min_examples):
    """Pairs where the history (all one-sided, >= min_examples) says the opposite of `order`."""
    out = []
    for i, a in enumerate(order):
        for b in order[i + 1:]:
            if wins[(b, a)] >= min_examples and wins[(a, b)] == 0:
                out.append(f"{b}>{a} ({wins[(b, a)]} cases)")
    return out


def derive(results, fallback, write=True, note="", min_examples=3):
    """Shared order from all payers; a payer gets its own order only where its own
    history clearly contradicts the shared one (>= min_examples one-sided cases)."""
    results = results.copy()
    results["reported"] = results.apply(reported_reason, axis=1)
    results = results[results["reported"] != "D99"]
    wins = pairwise(results)
    shared, conflicts, table = build_order(wins, fallback, fallback)

    # Pass 1: find payers whose own history clearly contradicts the pooled order.
    payer_orders, payer_notes, uncertain = {}, {}, {}
    payer_wins = {payer: pairwise(grp) for payer, grp in results.groupby("payer")}
    for payer, pw in payer_wins.items():
        contra = contradictions(shared, pw, min_examples)
        if contra:
            payer_notes[payer] = {"contradicts_shared": contra}

    # Pass 2: the shared order comes only from payers that use it; the others get their own.
    sharers = [p for p in payer_wins if p not in payer_notes]
    wins = pairwise(results[results["payer"].isin(sharers)])
    shared, conflicts, table = build_order(wins, fallback, fallback)
    for payer in payer_notes:
        order, c2, _ = build_order(payer_wins[payer], shared, shared)
        payer_orders[payer] = order
        payer_notes[payer]["conflicts"] = c2

    for payer, pw in payer_wins.items():
        order, ev = (payer_orders[payer], pw) if payer in payer_orders else (shared, wins)
        uncertain[payer] = sorted(f"{a}>{b}" for a, b in uncertain_pairs(ev, order, min_examples))

    out = {
        "_about": "Code precedence found in claims history by engine/precedence.py. "
                  "A human must review and set approved_by.",
        "approved_by": None,
        "derived_from": note,
        "order": shared,
        "payer_orders": payer_orders,
        "payer_notes": payer_notes,
        "conflicts": conflicts,
        "pairs": table,
        "uncertain_pairs": uncertain,
    }
    if write:
        with open(CONFIG / "precedence.json", "w") as f:
            json.dump(out, f, indent=2)
    return out
