"""Lead Qualification Agent: requirements -> status + reasons.

Deterministic on purpose: brokers must be able to see exactly why a lead got a status, and the
same lead must always get the same answer. Every reason cites a field the customer gave (or lacks).
"""

import re

from app.agents.extraction import canonical_city
from app.schemas import LeadRequirements, Qualification

OPT_OUT = r"\b(not interested|stop messaging|stop|unsubscribe|wrong number|don'?t contact|already bought)\b"
URGENT = r"^(immediate|this month|next month|within (\d|one|two|three) (days?|weeks?)|within (1|2|3|one|two|three) months?)$"
VISIT = r"\b(site visit|visit|see the (flat|property|house)|come and see|show me|tour)\b"


def qualify(req: LeadRequirements, message: str = "", served_cities: list[str] | None = None,
            cheapest_price: int | None = None) -> Qualification:
    low = message.lower()
    missing = [f for f, v in (("budget", req.budget_max or req.budget_min), ("location", req.location or req.city),
                              ("property type or bedrooms", req.property_type or req.bedrooms), ("buy or rent", req.intent)) if not v]

    if re.search(OPT_OUT, low):
        return Qualification(status="not_suitable", reasons=["Customer asked not to be contacted or is no longer looking."], missing_fields=missing)
    if served_cities and req.city and canonical_city(req.city) not in {canonical_city(c) for c in served_cities}:
        return Qualification(status="not_suitable", reasons=[f"Customer wants {req.city}; agency serves {', '.join(served_cities)}."], missing_fields=missing)
    if cheapest_price and req.budget_max and req.budget_max < cheapest_price * 0.5:
        return Qualification(status="not_suitable",
                             reasons=[f"Budget ₹{req.budget_max:,} is under half the cheapest comparable listing (₹{cheapest_price:,})."],
                             missing_fields=missing)

    have = []
    if req.budget_max or req.budget_min:
        have.append("budget stated")
    if req.location or req.city:
        have.append(f"location: {req.location or req.city}")
    if req.property_type or req.bedrooms:
        have.append(" ".join(x for x in [f"{req.bedrooms} BHK" if req.bedrooms else "", req.property_type or ""] if x))
    if req.intent:
        have.append(f"wants to {req.intent}")

    if not have:
        return Qualification(status="new", reasons=["No property requirements stated yet."], missing_fields=missing)

    core = bool((req.budget_max or req.budget_min) and (req.location or req.city) and (req.property_type or req.bedrooms))
    urgent = bool(req.timeline and re.match(URGENT, req.timeline))
    wants_visit = bool(re.search(VISIT, low))

    if req.timeline in ("exploring", "next year"):
        return Qualification(status="follow_up", reasons=have + [f"Timeline is '{req.timeline}', not an active search."], missing_fields=missing)
    if core and req.intent and (urgent or wants_visit):
        why = f"timeline: {req.timeline}" if urgent else "asked for a site visit"
        return Qualification(status="high_intent", reasons=have + [why], missing_fields=missing)
    if core:
        return Qualification(status="qualified", reasons=have + ["Budget, location and configuration are known."], missing_fields=missing)
    return Qualification(status="follow_up", reasons=have + [f"Missing: {', '.join(missing)}."], missing_fields=missing)
