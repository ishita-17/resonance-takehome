"""Local helper for the website: serves it and powers the "Ask Claude" button
(shown only on claims likely to be approved).

    python3 website/serve.py

Opens the site at http://127.0.0.1:8765. The Claude API key stays in this
process (from ANTHROPIC_API_KEY); the page never sees it. Explanations are
shown on screen only and are not saved. Only this computer can connect.
"""
import json
import sys
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))

from engine.clean import load_all           # noqa: E402
from engine.consistency import infer        # noqa: E402
from engine.engine import Engine            # noqa: E402
from engine.explain import claude_status, explain_one, facts_for  # noqa: E402

PORTS = range(8765, 8775)
ALLOWED_HOSTS = {f"{h}:{p}" for h in ("127.0.0.1", "localhost") for p in PORTS}


def load_facts():
    """Facts for each new claim: the detailed results plus how close it is to each limit."""
    print("Loading claims and running the rules engine (a few seconds)...")
    data = load_all()
    allc = pd.concat([data["history"], data["to_check"]], ignore_index=True)
    use_actual = (allc["source"] == "history").tolist()
    eng = Engine(data)
    forced, _ = infer(eng, allc, use_actual)
    res, _ = eng.run(allc, use_actual, forced=forced)
    margins = dict(zip(res["claim_id"], res["margins"]))

    det = pd.read_csv(ROOT / "outputs" / "predictions_detailed.csv", dtype=str, keep_default_na=False)
    facts = {}
    for r in det.to_dict("records"):
        row = dict(r, units=int(r["units"]), billed_amount=float(r["billed_amount"]),
                   evidence=json.loads(r["evidence"]) if r["evidence"] else {},
                   other_codes=json.loads(r["other_codes"]) if r["other_codes"] else [],
                   flags=[f for f in r["flags"].split(" | ") if f],
                   fix_steps=[{"text": t.split("] ", 1)[-1]} for t in r["fix_steps"].split(" | ") if t])
        facts[r["claim_id"]] = facts_for(row, margins.get(r["claim_id"]))
    return facts


class Handler(SimpleHTTPRequestHandler):
    facts = {}

    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(HERE), **kw)

    def _json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.headers.get("Host") not in ALLOWED_HOSTS:  # only pages served by this helper
            return self._json(403, {"error": "Not allowed."})
        if self.path != "/api/explain":
            return self._json(404, {"error": "Not found."})
        try:
            length = min(int(self.headers.get("Content-Length", 0)), 1000)
            claim_id = str(json.loads(self.rfile.read(length) or b"{}").get("claim_id", ""))
        except (ValueError, json.JSONDecodeError):
            return self._json(400, {"error": "Bad request."})
        if claim_id not in self.facts:
            return self._json(404, {"error": f"Unknown claim {claim_id}."})
        if self.facts[claim_id].get("predicted_status") != "likely to be approved":
            return self._json(400, {"error": "Claims likely to be denied already have Claude's explanation."})
        print(f"Asking Claude about {claim_id}...")
        text, error = explain_one(self.facts[claim_id])
        if error:
            return self._json(502, {"error": error})
        return self._json(200, {"claim_id": claim_id, "explanation": text})

    def log_message(self, fmt, *args):  # keep the terminal quiet except for Claude requests
        pass


def main():
    Handler.facts = load_facts()
    problem = claude_status()
    if problem:
        print(f"Note: Claude can't be used ({problem}). The site works, but the Ask Claude button will say so.")
    for port in PORTS:
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    else:
        sys.exit("No free port between 8765 and 8774.")
    url = f"http://127.0.0.1:{server.server_address[1]}/index.html"
    print(f"Website running at {url}  (press Ctrl+C to stop)")
    webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
