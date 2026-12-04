"""Document Intelligence Agent: brochures, floor plans, descriptions -> chunks -> cited answers.

Retrieval is BM25 over stored chunks (no vector DB to run: inventory documents per agency are small).
shortcut: lexical retrieval; add embeddings when a single agency passes a few thousand documents.
Answers come only from retrieved excerpts. Questions about title, ownership or legal status always
carry the statement that documents are not a legal verification.
"""

import io
import math
import re
from collections import Counter

from pypdf import PdfReader

from app.agents.llm import LLMUnavailable, call_json

STOP = set("a an the is are was were of to in on for and or with what which how much many does do this that it its by at as be from any there".split())
LEGAL = r"\b(title|owner(ship)?|encumbrance|legal|litigation|khata|patta|sale deed|mother deed|rera|approval|oc|occupancy certificate|clearance|dispute|verified)\b"
LEGAL_NOTE = ("Documents are not a legal verification. Title, ownership and approvals must be confirmed by a lawyer "
              "against the original records before any payment.")


def read_text(data: bytes, content_type: str) -> list[tuple[int, str]]:
    """Returns (page, text) pairs. Images have no text layer and return nothing."""
    if content_type == "application/pdf":
        reader = PdfReader(io.BytesIO(data))
        return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]
    if content_type.startswith("text/"):
        return [(1, data.decode("utf-8", errors="replace"))]
    return []


def chunk(pages: list[tuple[int, str]], size: int = 700) -> list[tuple[int, str]]:
    out = []
    for page, text in pages:
        paras = [p.strip() for p in re.split(r"\n\s*\n|(?<=[.!?])\s+(?=[A-Z])", text) if p.strip()]
        buf = ""
        for p in paras:
            if buf and len(buf) + len(p) > size:
                out.append((page, buf))
                buf = ""
            buf = f"{buf} {p}".strip()
        if buf:
            out.append((page, buf))
    return out


def extract_facts(text: str) -> dict:
    facts = {}
    patterns = {
        "rera_number": r"\b(PRM/KA/RERA/[\w/]+|TN/\d+/[\w/]+|P\d{11}|RERA\s*(?:No\.?|Number|Reg(?:istration)?\.?(?: No\.?)?)\s*:?\s*[\w/-]{6,})",
        "carpet_or_super_area": r"\b(\d{3,5})\s*(?:sq\.?\s?ft|sqft|square feet)\b",
        "configuration": r"\b([1-5](?:\.5)?)\s*BHK\b",
        "possession": r"\bpossession[^.\n]{0,40}?((?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d{4}|\d{4})",
        "price": r"(₹\s?[\d.,]+\s?(?:cr|crore|l|lakh|lakhs)?|Rs\.?\s?[\d.,]+\s?(?:cr|crore|lakh|lakhs)?)",
        "survey_number": r"\bsurvey\s*(?:no\.?|number)\s*:?\s*([\w/-]+)",
    }
    for key, pat in patterns.items():
        found = sorted({m.group(1) if m.groups() else m.group(0) for m in re.finditer(pat, text, re.I)})
        if found:
            facts[key] = found[:5]
    return facts


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]


def bm25(query: str, chunks: list, k: int = 4):
    """chunks: objects with .text. Returns [(score, chunk)] best first."""
    q = _tokens(query)
    docs = [_tokens(c.text) for c in chunks]
    if not q or not docs:
        return []
    n, avg = len(docs), sum(map(len, docs)) / len(docs) or 1
    df = Counter(t for d in docs for t in set(d))
    scored = []
    for c, d in zip(chunks, docs):
        tf = Counter(d)
        s = sum(math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5)) * tf[t] * 2.2 / (tf[t] + 1.2 * (0.25 + 0.75 * len(d) / avg))
                for t in q if t in tf)
        if s > 0:
            scored.append((s, c))
    return sorted(scored, key=lambda x: -x[0])[:k]


def _best_sentences(question: str, text: str, n: int = 2) -> str:
    q = set(_tokens(question))
    sents = [s.strip() for s in re.split(r"(?<=[.!?\n])\s+", text) if s.strip()]
    ranked = sorted(sents, key=lambda s: -len(q & set(_tokens(s))))
    return " ".join(s for s in ranked[:n] if q & set(_tokens(s)))


def answer(question: str, hits) -> tuple[dict, dict]:
    """hits: [(score, chunk, filename)]. Returns (result, meta)."""
    legal = bool(re.search(LEGAL, question, re.I))
    if not hits:
        missing = ["No uploaded document mentions this."]
        if legal:
            missing.append(LEGAL_NOTE)
        return {"answer": "The uploaded documents do not contain this information.", "answered": False, "missing": missing}, {"provider": "rules"}

    excerpts = "\n\n".join(f"[{i + 1}] ({fn}, page {c.page}) {c.text}" for i, (_, c, fn) in enumerate(hits))
    meta = {"provider": "rules"}
    try:
        res = call_json("Answer the broker's question using only the numbered excerpts. Cite like [1]. If the excerpts do not "
                        "answer it, say so and set answered false. Never state that a title is clear or a property is legally "
                        'verified. Return JSON {"answer": str, "answered": bool, "missing": [str]}',
                        f"Question: {question}\n\nExcerpts:\n{excerpts}")
        result = {"answer": str(res.data.get("answer", "")), "answered": bool(res.data.get("answered")),
                  "missing": list(res.data.get("missing") or [])}
        meta = {"provider": res.provider, "input_tokens": res.input_tokens, "output_tokens": res.output_tokens}
    except LLMUnavailable:
        best = _best_sentences(question, hits[0][1].text)
        result = {"answer": f"From {hits[0][2]}, page {hits[0][1].page}: {best}" if best else "The closest excerpts are cited below; none states this directly.",
                  "answered": bool(best), "missing": [] if best else ["No sentence directly answers the question."]}
    except Exception as exc:
        best = _best_sentences(question, hits[0][1].text)
        result = {"answer": best or "See the cited excerpts.", "answered": bool(best), "missing": []}
        meta = {"provider": "rules", "status": "fallback", "error": f"LLM failed: {exc}"}
    if legal:
        result["missing"].append(LEGAL_NOTE)
    return result, meta
