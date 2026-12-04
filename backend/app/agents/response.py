"""WhatsApp Response Agent and Follow-up Assistant: drafts only, never sends.

The LLM draft (when a provider is configured) passes an unsupported-claims check: every rupee
figure and property it mentions must come from the matches it was given, and it may not promise
things the data cannot back (discounts, legal clearance, guaranteed returns). A draft that fails
falls back to the deterministic template, and the fallback is recorded on the execution.
"""

import re

from app.agents.llm import LLMUnavailable, call_json
from app.agents.matching import inr
from app.schemas import LeadRequirements, MatchResult, Qualification

BANNED = r"\b(guaranteed?|discount|best price|legally (clear|verified)|clear title|rera approved|100% (safe|secure)|assured returns?|last unit|only \d+ left)\b"
ASK = {"budget": "What budget range are you working with?", "location": "Which areas would you like to live in?",
       "property type or bedrooms": "How many bedrooms do you need?", "buy or rent": "Are you looking to buy or rent?"}


def _wants(req: LeadRequirements) -> str:
    parts = [f"{req.bedrooms} BHK" if req.bedrooms else "",
             (req.property_type or "").replace("_", " ") if req.property_type not in (None, "apartment") or not req.bedrooms else "",
             f"in {req.location or req.city}" if req.location or req.city else "",
             f"to {req.intent}" if req.intent else ""]
    return " ".join(p for p in parts if p)


def _a(phrase: str) -> str:
    return ("an " if phrase[:1].lower() in "aeiou" else "a ") + phrase


def template_reply(req: LeadRequirements, q: Qualification, matches: list[MatchResult], signature: str | None) -> str:
    hello = f"Hi {req.name.split()[0]}," if req.name else "Hi,"
    lines = [hello]
    wants = _wants(req)
    if q.status == "not_suitable":
        if any("not to be contacted" in r for r in q.reasons):
            lines.append("Understood, we won't message you again. Thank you, and all the best with your search.")
        else:
            lines.append("Thank you for your message. We don't have options that fit this right now; "
                         "I'll keep your details and reach out only if something suitable comes in.")
    elif matches:
        lines.append(f"Thanks for your message. For {_a(wants)}, these are available with us now:" if wants
                     else "Thanks for your message. These are available with us now:")
        for i, m in enumerate(matches[:3], 1):
            bhk = f"{m.bedrooms} BHK, " if m.bedrooms else ""
            elsewhere = f" (outside {req.location})" if req.location and m.location.lower() != req.location.lower() else ""
            lines.append(f"{i}. {m.title}, {m.location}{elsewhere}: {bhk}{inr(m.price, m.listing_type == 'rent')}")
        if q.status in ("qualified", "high_intent"):
            lines.append("Would you like to see any of these this week? Tell me a day and time that suits you and I will set up a site visit.")
        elif q.missing_fields:
            lines.append(ASK[q.missing_fields[0]])
    elif wants:
        lines.append(f"Thanks for your message. I don't have {_a(wants)} that fits right now.")
        lines.append(ASK[q.missing_fields[0]] if q.missing_fields else "I'll message you as soon as a matching listing comes in.")
    else:
        lines.append("Thanks for reaching out. To share the right options, could you tell me the area, budget and number of bedrooms you are looking for?")
    if signature:
        lines.append(signature)
    return "\n".join(lines)


def unsupported_claims(text: str, matches: list[MatchResult]) -> list[str]:
    problems = []
    allowed_amounts = {m.price for m in matches}
    allowed_strings = {inr(m.price, m.listing_type == "rent").split("/")[0] for m in matches}
    for mm in re.finditer(r"₹\s?[\d,.]+\s?(?:cr|l|lakh|lakhs|crore)?", text, re.I):
        token = mm.group(0).strip()
        digits = re.sub(r"[^\d]", "", token)
        if token not in allowed_strings and not any(digits == str(a) for a in allowed_amounts) \
                and not any(token.replace(" ", "").lower().startswith(s.replace(" ", "").lower()) for s in allowed_strings):
            problems.append(f"price not in matched listings: {token}")
    if re.search(BANNED, text, re.I):
        problems.append(f"unsupported promise: {re.search(BANNED, text, re.I).group(0)}")
    if re.search(r"price text|known requirements|qualification:|customer message:", text, re.I):
        problems.append("prompt wording leaked into the reply")
    for code in re.findall(r"\bPW-[A-Z]{3}-\d{3}\b", text):
        if code not in {m.code for m in matches}:
            problems.append(f"unknown property code {code}")
    return problems


SYSTEM = """You are a property consultant's assistant in India, drafting a WhatsApp reply for the broker to review.
Rules: under 90 words; warm and plain, no exclamation marks; only mention the listings provided, written exactly as given
(title, locality, configuration and price); never promise discounts, legal clearance, approvals or availability beyond what is
given; if requirements are missing, ask one question; if the customer is qualified, suggest a site visit.
Return JSON: {"reply": "..."}"""


def draft_reply(req: LeadRequirements, q: Qualification, matches: list[MatchResult], message: str,
                signature: str | None = None) -> tuple[str, dict]:
    fallback = template_reply(req, q, matches, signature)
    if q.status == "not_suitable":  # opt-outs and closings use the fixed, polite wording: nothing to improvise
        return fallback, {"provider": "rules"}
    try:
        listings = "\n".join(f"- {m.title}, {m.location}, {f'{m.bedrooms} BHK, ' if m.bedrooms else ''}{inr(m.price, m.listing_type == 'rent')}"
                             for m in matches[:3]) or "none"
        res = call_json(SYSTEM, f"Customer message: {message}\nKnown requirements: {req.model_dump_json(exclude_none=True)}\n"
                                f"Qualification: {q.status}; missing: {q.missing_fields}\nAvailable matches:\n{listings}\n"
                                f"Sign off with: {signature or 'nothing'}")
    except LLMUnavailable:
        return fallback, {"provider": "rules"}
    except Exception as exc:  # provider error: keep working on the template
        return fallback, {"provider": "rules", "status": "fallback", "error": f"LLM failed: {exc}"}
    reply = str(res.data.get("reply", "")).strip()
    problems = unsupported_claims(reply, matches) if reply else ["empty reply"]
    meta = {"provider": res.provider, "input_tokens": res.input_tokens, "output_tokens": res.output_tokens}
    if problems:
        return fallback, meta | {"status": "fallback", "error": "; ".join(problems)}
    return reply, meta


def draft_follow_up(name: str | None, req: LeadRequirements, matches: list[MatchResult], note: str | None,
                    signature: str | None = None) -> str:
    hello = f"Hi {name.split()[0]}," if name else "Hi,"
    wants = _wants(req)
    lines = [hello, f"Following up on your search for {_a(wants)}." if wants else "Following up on your property search."]
    if matches:
        m = matches[0]
        lines.append(f"{m.title} in {m.location} at {inr(m.price, m.listing_type == 'rent')} is still available. Would you like to visit it?")
    else:
        lines.append("Are you still looking? If anything has changed in your requirements, let me know and I will share fresh options.")
    if signature:
        lines.append(signature)
    return "\n".join(lines)
