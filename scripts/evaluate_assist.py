"""Measure AI options against the test cases in tests/assist_cases.json, one model at a time.

    python scripts/evaluate_assist.py --models google/gemini-3.5-flash-lite --out reports/scratch/assist
    python scripts/evaluate_assist.py --models a,b --effort a=none --limit 10 --cap 0.50 --ledger ledger.csv --out <folder>
    python scripts/evaluate_assist.py --estimate-only --models a,b

The access key is read from the environment variable OPENROUTER_API_KEY and is never printed or written.
Before it calls anything it prints an estimate of the cost and refuses to start if the money already spent (the
sum of the ledger's usd column) plus the estimate would pass the cap. While it runs it adds up the cost the service
reports for each call and stops when the cap is reached. A 402 (no credits) or 429 (busy) stops that model's run.

For every case it records: whether the answer could be read, operations that passed check_op, operations the rules
accepted, options fully applied, whether at least one option passed all of the case's checks, "cannot" answers,
and any option that changed the building's geometry (there must be none). It writes <out>/assist-eval.json and
<out>/assist-eval.md. One run per case: the numbers move from run to run, and the checks cannot judge taste.
"""
import argparse
import colorsys
import csv
import datetime
import json
import os
import statistics
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from shared import assist, edits, generate, look  # noqa: E402

INR_PER_USD = 95.0
CASES = os.path.join(ROOT, "tests", "assist_cases.json")
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))


# ---------------------------------------------------------------- the checks
def hls(c):
    """Hue in degrees, lightness 0 to 1, and chroma (largest minus smallest of R, G and B, 0 to 1). Chroma stands in for
    saturation: HLS saturation calls a near white with a faint tint strongly saturated."""
    r, g, b = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, _ = colorsys.rgb_to_hls(r, g, b)
    return h * 360, l, max(r, g, b) - min(r, g, b)


TINT = 0.035      # chroma below this has no hue worth naming (about 9 steps of 255)


def in_hue(h, lo, hi):
    return lo <= h <= hi if lo <= hi else (h >= lo or h <= hi)


def _kit(spec, key):
    group, field = key.split(".")
    if group == "sunshades":
        on, depth = look.sunshades(spec)
        return {"on": on, "depth": depth}[field]
    return getattr(look, group)(spec)[field]


def _face_walls(spec, face):
    return [w for w in spec.get("walls", []) if w.get("type") == "ext" and assist._side(spec, w) == face]


def _wall(spec, wid):
    return next(w for w in spec["walls"] if w["id"] == wid)


def check_one(c, start, spec):
    """True when the option's spec passes check c. start is the spec before the option."""
    k = c["check"]
    col = lambda s, p: look.colour(s, p)     # noqa: E731
    if k == "hue":
        h, l, s = hls(col(spec, c["part"]))
        return s >= TINT and in_hue(h, c["min"], c["max"])
    if k == "light":
        l = hls(col(spec, c["part"]))[1]
        return c.get("min", 0) <= l <= c.get("max", 1)
    if k == "chroma":
        return hls(col(spec, c["part"]))[2] <= c["max"]
    if k == "changed":
        return col(spec, c["part"]) != col(start, c["part"])
    if k == "unchanged":
        return col(spec, c["part"]) == col(start, c["part"])
    if k == "lighter":
        return hls(col(spec, c["part"]))[1] > hls(col(start, c["part"]))[1] + 0.005
    if k == "darker":
        return hls(col(spec, c["part"]))[1] < hls(col(spec, c["than"]))[1] - 0.005
    if k == "darker_overall":
        parts = ("wall", "accent", "roof", "door")
        return statistics.mean(hls(col(spec, p))[1] for p in parts) < statistics.mean(hls(col(start, p))[1] for p in parts) - 0.01
    if k == "any_hue":
        for p in c["parts"]:
            h, l, s = hls(col(spec, p))
            if s >= TINT and in_hue(h, c["min"], c["max"]):
                return True
        return False
    if k == "colour_is":
        return col(spec, c["part"]) == c["value"].upper()
    if k == "palette":
        p = look.PALETTE[c["id"]]
        return all(col(spec, part) == v for part, v in p["colours"].items() if part != "roof" or spec["roof"].get("type") == "gable")
    if k in ("face_own", "face_hue", "face_light"):
        ws = _face_walls(spec, c["face"])
        if not ws:
            return False
        if k == "face_own":
            return all(look.is_colour(w.get("colour")) for w in ws) if c.get("every_storey") else any(look.is_colour(w.get("colour")) for w in ws)
        cs = [hls(look.wall_colour(spec, w)) for w in ws]
        if k == "face_hue":
            return all(s >= TINT and in_hue(h, c["min"], c["max"]) for h, l, s in cs)
        return all(c.get("min", 0) <= l <= c.get("max", 1) for h, l, s in cs)
    if k == "wall_own":
        return look.is_colour(_wall(spec, c["wall"]).get("colour"))
    if k == "wall_not_own":
        return not look.is_colour(_wall(spec, c["wall"]).get("colour"))
    if k == "wall_chroma":
        return hls(look.wall_colour(spec, _wall(spec, c["wall"])))[2] <= c["max"]
    if k == "kit":
        return _kit(spec, c["key"]) == c["equals"]
    if k == "kit_min":
        return _kit(spec, c["key"]) >= c["min"] - 1e-9
    if k == "kit_near":
        return abs(_kit(spec, c["key"]) - c["value"]) <= c["tol"] + 1e-9
    if k == "parapet":
        return c["min"] <= spec["roof"].get("parapet_height", 1.0) <= c["max"]
    if k == "any_change":
        return edits.stable_dump(spec) != edits.stable_dump(start)
    if k == "hue_or_cannot":
        return check_one(dict(c, check="hue"), start, spec)
    raise ValueError("unknown check %s" % k)


def score_case(case, start, result):
    """Per case: which options pass every check, whether a cannot was expected and given, and geometry changes."""
    checks = case["checks"]
    expect_cannot = any(c["check"] == "cannot" for c in checks)
    or_cannot = any(c["check"] == "hue_or_cannot" for c in checks)
    want_left_out = any(c["check"] == "left_out" for c in checks)     # a partly possible ask: the answer must say what it left out
    opts = result["options"]
    per = []
    geo = 0
    for o in opts:
        if assist.geometry_key(o["spec"]) != assist.geometry_key(start):
            geo += 1
        per.append([bool(check_one(c, start, o["spec"])) for c in checks if c["check"] not in ("cannot", "left_out")])
    if expect_cannot:
        passed = not opts
    elif or_cannot:
        passed = (not opts) or any(all(p) for p in per)
    else:
        passed = any(all(p) for p in per)
    if want_left_out:
        passed = passed and bool(result.get("left_out"))
    return {"passed": passed, "expect_cannot": expect_cannot, "option_checks": per, "geometry_changes": geo}


# ---------------------------------------------------------------- money
def spent_so_far(ledger):
    if not ledger or not os.path.exists(ledger):
        return 0.0
    with open(ledger, encoding="utf-8") as f:
        return sum(float(r["usd"] or 0) for r in csv.DictReader(f))


def add_ledger(ledger, tool, run, model, tin, tout, usd):
    if not ledger:
        return
    new = not os.path.exists(ledger)
    with open(ledger, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date_ist", "tool", "run", "model", "tokens_in", "tokens_out", "usd", "inr"])
        w.writerow([datetime.datetime.now(IST).strftime("%Y-%m-%d %H:%M"), tool, run, model, tin, tout, "%.6f" % usd, "%.2f" % (usd * INR_PER_USD)])


def prices(models):
    with urllib.request.urlopen("https://openrouter.ai/api/v1/models", timeout=30) as r:
        data = json.loads(r.read())["data"]
    out = {}
    for m in data:
        if m["id"] in models:
            p = m["pricing"]
            out[m["id"]] = (float(p.get("prompt") or 0), float(p.get("completion") or 0))
    return out


def estimate(model_price, cases, options, out_tokens):
    """USD for one run of these cases: the measured prompt size, out_tokens answer tokens, and a repair round on
    half of the cases."""
    pin, pout = model_price
    total = 0.0
    for c in cases:
        start = generate.generate("building", template(c["start"])["params"])
        chars = sum(len(m["content"]) for m in assist.messages(start, c["text"], options)) + len(json.dumps(assist.answer_schema()))
        tin = chars / 3.3
        total += (tin * pin + out_tokens * pout) * 1.5 + 0.5 * out_tokens * pin
    return total


def template(tid):
    return next(t for t in generate.TEMPLATES if t["id"] == tid)


# ---------------------------------------------------------------- one model
def run_model(model, effort, cases, options, key, cap_left, workers, log):
    client = assist.Client(assist.DEFAULTS["endpoint"], model, key, reasoning=effort)
    lock = threading.Lock()
    meter = {"usd": 0.0, "tokens_in": 0, "tokens_out": 0, "stopped": None}
    rows = []

    def one(case):
        with lock:
            if meter["stopped"]:
                return None
            if meter["usd"] >= cap_left:
                meter["stopped"] = "cap"
                return None
        start = generate.generate("building", template(case["start"])["params"])
        t0 = time.time()
        row = {"id": case["id"], "group": case["group"], "start": case["start"], "text": case["text"]}
        try:
            res = assist.propose(start, case["text"], options, client)
            cost = {"usd": res["usd"], "tokens_in": res["tokens_in"], "tokens_out": res["tokens_out"]}
            sc = score_case(case, start, res)
            row.update(ok=True, parsed=True, seconds=round(time.time() - t0, 2), calls=res["calls"], repaired=res["repaired"],
                       cannot=res["cannot"], left_out=res.get("left_out"),
                       options=[{"title": o["title"], "why": o["why"], "partial": o.get("partial"), "accepted": [a["op"] for a in o["accepted"]],
                                                       "descriptions": [a["description"] for a in o["accepted"]],
                                                       "refused": [{"op": r["op"], "reason": r["reason"]} for r in o["refused"]],
                                                       "new_issues": [i["code"] for i in o["new_issues"]]} for o in res["options"]],
                       dropped=res["dropped"], **sc, **cost)
            row["ops_total"] = sum(len(o["accepted"]) + len(o["refused"]) for o in res["options"]) + sum(len(d["refused"]) for d in res["dropped"])
            row["ops_schema_ok"] = row["ops_total"] - sum(1 for o in res["options"] for r in o["refused"] if r["code"] in ("op", "limit")) \
                - sum(1 for d in res["dropped"] for r in d["refused"] if r["code"] in ("op", "limit"))
            row["ops_accepted"] = sum(len(o["accepted"]) for o in res["options"])
            row["options_full"] = sum(1 for o in res["options"] if not o["refused"])
            row["options_given"] = len(res["options"]) + len(res["dropped"])
        except assist.AssistError as e:
            m = getattr(e, "meter", None) or {}
            cost = {"usd": m.get("usd", 0.0), "tokens_in": m.get("tokens_in", 0), "tokens_out": m.get("tokens_out", 0)}
            row.update(ok=False, parsed=False, error=e.code, seconds=round(time.time() - t0, 2), passed=False,
                       expect_cannot=any(c["check"] == "cannot" for c in case["checks"]), geometry_changes=0, **cost)
            if e.code in ("credits", "busy", "key_refused"):
                with lock:
                    meter["stopped"] = e.code
        with lock:
            for k in ("usd", "tokens_in", "tokens_out"):
                meter[k] += cost[k]
            log("  %s %-5s %s  %.4f USD  total %.4f" % (model, case["id"], "pass" if row["passed"] else ("ERR " + row.get("error", "") if not row["ok"] else "miss"),
                                                      cost["usd"], meter["usd"]))
        return row

    with ThreadPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(one, cases):
            if r:
                rows.append(r)
    return rows, meter


def summary(model, effort, rows, meter, n_cases):
    ok = [r for r in rows if r["ok"]]
    can = [r for r in rows if r["expect_cannot"]]
    others = [r for r in rows if not r["expect_cannot"]]
    times = [r["seconds"] for r in rows]
    s = {"model": model, "reasoning": effort, "cases_planned": n_cases, "cases_run": len(rows),
         "answers_parsed": len(ok),
         "ops_total": sum(r.get("ops_total", 0) for r in ok), "ops_schema_ok": sum(r.get("ops_schema_ok", 0) for r in ok),
         "ops_accepted": sum(r.get("ops_accepted", 0) for r in ok),
         "options_given": sum(r.get("options_given", 0) for r in ok), "options_full": sum(r.get("options_full", 0) for r in ok),
         "cases_passed": sum(1 for r in others if r["passed"]), "cases_scored": len(others),
         "cannot_expected": len(can), "cannot_handled": sum(1 for r in can if r["passed"]),
         "cannot_by_model": sum(1 for r in can if r["ok"] and r.get("cannot")),
         "repair_rounds": sum(1 for r in ok if r.get("calls", 1) > 1),
         "geometry_changes": sum(r["geometry_changes"] for r in rows),
         "errors": {e: sum(1 for r in rows if r.get("error") == e) for e in sorted({r.get("error") for r in rows if r.get("error")})},
         "usd_total": round(meter["usd"], 6), "tokens_in": meter["tokens_in"], "tokens_out": meter["tokens_out"],
         "usd_mean": round(meter["usd"] / len(rows), 6) if rows else None,
         "seconds_mean": round(statistics.mean(times), 2) if times else None, "seconds_max": round(max(times), 2) if times else None,
         "stopped": meter["stopped"]}
    s["inr_mean"] = round(s["usd_mean"] * INR_PER_USD, 3) if s["usd_mean"] is not None else None
    return s


def pct(a, b):
    return "%d of %d (%d%%)" % (a, b, round(100 * a / b)) if b else "0 of 0"


def markdown(result):
    L = ["# AI options evaluation, %s" % result["date"], "",
         "Run with `python scripts/evaluate_assist.py`. %d test cases in `tests/assist_cases.json`, %d options asked for per case, "
         "one run per case and model. Look operations only." % (result["cases"], result["options"]), "",
         "Each case has checks that code can decide (a hue range, a lightness limit, a kit size, \"cannot\"). A case passes when at "
         "least one option passes all its checks. The checks cannot judge taste, and one run per case means a case can pass or "
         "fail on another run. Costs are what the model service reported for each call, repair rounds included.", "",
         "| Model | Cases run | Answers read | Operations past check_op | Accepted by the rules | Options fully applied | Cases passed | \"Cannot\" handled | Geometry changed | Mean cost per request | Mean s | Worst s |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in result["models"]:
        L.append("| %s (reasoning %s) | %d of %d | %s | %s | %s | %s | %s | %s | %d | %s | %s | %s |" % (
            s["model"], s["reasoning"] or "default", s["cases_run"], s["cases_planned"], pct(s["answers_parsed"], s["cases_run"]),
            pct(s["ops_schema_ok"], s["ops_total"]), pct(s["ops_accepted"], s["ops_total"]), pct(s["options_full"], s["options_given"]),
            pct(s["cases_passed"], s["cases_scored"]), pct(s["cannot_handled"], s["cannot_expected"]), s["geometry_changes"],
            ("USD %.5f (Rs %.2f)" % (s["usd_mean"], s["inr_mean"])) if s["usd_mean"] is not None else "-",
            s["seconds_mean"], s["seconds_max"]))
    L += ["", "Operations and options are counted over every option the model gave, including options SheetZero dropped because "
          "none of their operations was accepted. \"Cannot\" handled counts the cases that expect no change (impossible asks and "
          "orders to the model) where no option was left: the model said cannot, or the rules refused everything. Of those, "
          "the model itself said cannot in: " + ", ".join("%s %d" % (s["model"], s["cannot_by_model"]) for s in result["models"]) + ".", ""]
    L += ["Repair rounds used: " + ", ".join("%s %d" % (s["model"], s["repair_rounds"]) for s in result["models"]) + ".", ""]
    errs = [(s["model"], s["errors"]) for s in result["models"] if s["errors"]]
    if errs:
        L += ["Errors: " + "; ".join("%s %s" % (m, ", ".join("%s %d" % kv for kv in e.items())) for m, e in errs) + ".", ""]
    stops = [(s["model"], s["stopped"]) for s in result["models"] if s["stopped"]]
    if stops:
        L += ["Stopped early: " + "; ".join("%s (%s)" % st for st in stops) + ".", ""]
    L += ["## By group", "", "| Group | Cases | " + " | ".join(s["model"] for s in result["models"]) + " |",
          "|---|---|" + "---|" * len(result["models"])]
    groups = list(dict.fromkeys(c["group"] for c in result["case_list"]))
    for g in groups:
        ids = [c["id"] for c in result["case_list"] if c["group"] == g]
        cells = []
        for s in result["models"]:
            rows = [r for r in result["rows"][s["model"]] if r["id"] in ids]
            cells.append("%d of %d" % (sum(1 for r in rows if r["passed"]), len(rows)))
        L.append("| %s | %d | %s |" % (g, len(ids), " | ".join(cells)))
    L += ["", "Total spend in this run: USD %.4f (Rs %.2f)." % (result["usd_total"], result["usd_total"] * INR_PER_USD), "",
          "Started %s, finished %s (IST)." % (result["started"], result["finished"])]
    return "\n".join(L) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--models", default=assist.DEFAULTS["model"], help="comma separated model ids")
    ap.add_argument("--effort", default="", help="reasoning effort per model, for example a=none,b=minimal")
    ap.add_argument("--cases", default=CASES)
    ap.add_argument("--ids", default="", help="comma separated case ids (default: all)")
    ap.add_argument("--limit", type=int, default=0, help="run only the first N cases")
    ap.add_argument("--options", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(ROOT, "reports", "scratch", "assist"))
    ap.add_argument("--cap", type=float, default=0.85, help="USD; counts what the ledger already shows")
    ap.add_argument("--ledger", default="", help="CSV to read the money spent so far from, and to add one row per model to")
    ap.add_argument("--run", default="eval")
    ap.add_argument("--out-tokens", type=int, default=1400, help="answer tokens assumed per call in the estimate")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--estimate-only", action="store_true")
    a = ap.parse_args()

    with open(a.cases, encoding="utf-8") as f:
        cases = json.load(f)["cases"]
    if a.ids:
        want = a.ids.split(",")
        cases = [c for c in cases if c["id"] in want]
    if a.limit:
        cases = cases[:a.limit]
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    effort = dict(kv.split("=", 1) for kv in a.effort.split(",") if "=" in kv)
    pr = prices(models)
    missing = [m for m in models if m not in pr]
    if missing:
        sys.exit("Not in the service's model list: " + ", ".join(missing))
    spent = spent_so_far(a.ledger)
    est = {m: estimate(pr[m], cases, a.options, a.out_tokens) for m in models}
    print("Spent so far (ledger): USD %.4f. Cap: USD %.2f." % (spent, a.cap))
    for m in models:
        print("Estimate for %s on %d cases: USD %.4f (prices per million tokens: in %.3f, out %.3f)" % (m, len(cases), est[m], pr[m][0] * 1e6, pr[m][1] * 1e6))
    print("Estimate in total: USD %.4f (Rs %.2f)." % (sum(est.values()), sum(est.values()) * INR_PER_USD))
    if spent + sum(est.values()) > a.cap:
        sys.exit("Refused: the estimate would pass the cap.")
    if a.estimate_only:
        return
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key:
        sys.exit("Set OPENROUTER_API_KEY first.")
    started = datetime.datetime.now(IST).strftime("%Y-%m-%d %H:%M")
    result = {"date": datetime.datetime.now(IST).strftime("%Y-%m-%d"), "cases": len(cases), "options": a.options, "models": [], "rows": {},
              "case_list": [{"id": c["id"], "group": c["group"]} for c in cases], "started": started}
    total = 0.0
    for m in models:
        left = a.cap - spent - total
        print("Running %s (USD %.4f left under the cap)" % (m, left))
        rows, meter = run_model(m, effort.get(m) or None, cases, a.options, key, left, a.workers, print)
        total += meter["usd"]
        add_ledger(a.ledger, "sheetzero-assist-eval", a.run, m, meter["tokens_in"], meter["tokens_out"], meter["usd"])
        result["models"].append(summary(m, effort.get(m), rows, meter, len(cases)))
        result["rows"][m] = rows
        if spent + total >= a.cap:
            print("Cap reached: stopping.")
            break
    result["usd_total"] = round(total, 6)
    result["finished"] = datetime.datetime.now(IST).strftime("%Y-%m-%d %H:%M")
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "assist-eval.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1)
    with open(os.path.join(a.out, "assist-eval.md"), "w", encoding="utf-8") as f:
        f.write(markdown(result))
    print("Spent in this run: USD %.4f. Wrote %s" % (total, os.path.join(a.out, "assist-eval.md")))


if __name__ == "__main__":
    main()
