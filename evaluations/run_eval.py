"""Measures the agents against evaluations/dataset.json. Run from backend/:  python ../evaluations/run_eval.py

Reports per-field extraction accuracy, qualification accuracy, top-1 matching correctness, unsupported
claims in drafted replies and crashes. Uses whichever LLM provider .env configures (rules mode without keys).
Results are written to evaluations/results.json; nothing here is an estimate.
"""

import json
import sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from app.agents import extraction, matching, qualification, response  # noqa: E402
from app.agents.llm import LLMUnavailable, call_json  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.seed import PROPS  # noqa: E402

FIELDS = ["name", "phone", "location", "city", "property_type", "bedrooms", "budget_min", "budget_max", "intent", "timeline", "amenities"]
inventory = [SimpleNamespace(id=i, code=f"PW-{i:03d}", title=t, location=loc, city=city, property_type=kind, listing_type=lt, price=price,
                             bedrooms=bed, amenities=amen, availability="available")
             for i, (t, loc, city, kind, lt, price, bed, _b, _s, amen, _f) in enumerate(PROPS, 1)]
known = {p.location: p.city for p in inventory}


FALLBACKS = []


def extract(msg: str):
    """Mirrors app/services/pipeline.extract: a provider error falls back to rules and is counted, not a crash."""
    rules = extraction.extract_rules(msg, None, known)
    try:
        return extraction.merge_llm(call_json(extraction.LLM_SYSTEM, msg, 500).data, rules, msg)
    except LLMUnavailable:
        return rules
    except Exception as exc:
        FALLBACKS.append(f"{type(exc).__name__}: {str(exc)[:80]}")
        return rules


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else "dataset.json"
    cases = json.loads((HERE / name).read_text(encoding="utf-8"))["cases"]
    field_hits = {f: [0, 0] for f in FIELDS}
    rows, crashes, claim_violations = [], 0, []
    status_ok = match_ok = exact = 0
    for c in cases:
        try:
            req = extract(c["message"])
            q = qualification.qualify(req, c["message"], ["Bengaluru", "Chennai"])
            ms = matching.match(req, inventory, 3)
            draft, _ = response.draft_reply(req, q, ms, c["message"], "- Demo Realty")
        except Exception as exc:  # failure handling is part of what we measure
            crashes += 1
            rows.append({"id": c["id"], "crash": repr(exc)})
            continue
        got = req.model_dump()
        wrong = []
        for f in FIELDS:
            exp = c["expected"].get(f, [] if f == "amenities" else None)
            val = got[f]
            ok = sorted(val) == sorted(exp) if f == "amenities" else val == exp
            field_hits[f][0] += ok
            field_hits[f][1] += 1
            if not ok:
                wrong.append(f"{f}: got {val!r}, expected {exp!r}")
        exact += not wrong
        status_ok += q.status == c["expected_status"]
        top = ms[0].title if ms else None
        match_ok += top == c["expected_top_match"]
        problems = response.unsupported_claims(draft, ms)
        if problems:
            claim_violations.append({"id": c["id"], "problems": problems})
        # relevance: with matches the reply names the top one; an opt-out gets no question and no listing;
        # otherwise the reply asks for what is missing or says plainly that nothing fits yet
        if q.status == "not_suitable":
            relevant = "?" not in draft and not ms
        elif ms:
            relevant = top in draft
        else:
            relevant = "?" in draft or "don't have" in draft
        rows.append({"id": c["id"], "wrong_fields": wrong, "status": q.status, "expected_status": c["expected_status"],
                     "top_match": top, "expected_top_match": c["expected_top_match"], "reply_relevant": relevant})

    n = len(cases)
    summary = {
        "provider": get_settings().active_llm,
        "cases": n,
        "field_accuracy": {f: round(h / t * 100, 1) for f, (h, t) in field_hits.items()},
        "overall_field_accuracy": round(sum(h for h, _ in field_hits.values()) / sum(t for _, t in field_hits.values()) * 100, 1),
        "cases_fully_correct": exact,
        "qualification_accuracy": round(status_ok / n * 100, 1),
        "top1_match_accuracy": round(match_ok / n * 100, 1),
        "replies_relevant": sum(r.get("reply_relevant", False) for r in rows),
        "unsupported_claim_violations": len(claim_violations),
        "crashes": crashes,
        "llm_calls_fell_back_to_rules": len(FALLBACKS),
    }
    (HERE / f"results-{Path(name).stem}.json").write_text(json.dumps({"summary": summary, "cases": rows, "claim_violations": claim_violations},
                                                  indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    for r in rows:
        issues = r.get("wrong_fields") or []
        if r.get("crash") or issues or r["status"] != r["expected_status"] or r["top_match"] != r["expected_top_match"]:
            print(r["id"], r.get("crash") or "", "; ".join(issues),
                  "" if r.get("crash") or r["status"] == r["expected_status"] else f"| status {r['status']} != {r['expected_status']}",
                  "" if r.get("crash") or r["top_match"] == r["expected_top_match"] else f"| match {r['top_match']} != {r['expected_top_match']}")


if __name__ == "__main__":
    main()
