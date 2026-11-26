"""Work out the code precedence from the whole history and write
config/precedence.json for human sign-off.

    python3 -m engine.derive_precedence
"""
import pandas as pd

from . import precedence as P
from .clean import load_all
from .engine import Engine
from .evaluate import GUESS


def main():
    data = load_all()
    allc = pd.concat([data["history"], data["to_check"]], ignore_index=True)
    probe = Engine(data, precedence={"order": GUESS})
    res, _ = probe.run(allc, (allc["source"] == "history").tolist())
    rows = data["history"][["claim_id", "payer", "denial_code", "remark"]].merge(res, on="claim_id")
    out = P.derive(rows, GUESS, write=True,
                   note="whole history; history outcomes and new-claim predictions on one timeline")
    print("Shared order:", " > ".join(out["order"]))
    for payer, order in out["payer_orders"].items():
        print(f"{payer} order:", " > ".join(order), "| because:", out["payer_notes"][payer]["contradicts_shared"])
    print("Written to engine/config/precedence.json (approved_by is empty until a human signs off).")


if __name__ == "__main__":
    main()
