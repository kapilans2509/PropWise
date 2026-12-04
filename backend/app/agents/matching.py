"""Property Matching Agent: lead requirements x live inventory -> ranked matches with reasons.

Only properties that exist in the database and are 'available' are considered. The score is
the share of points earned over the criteria the customer actually stated, so a lead that only
gave a budget and a locality is not penalised for unstated preferences.
"""

from app.agents.extraction import canonical_city
from app.schemas import LeadRequirements, MatchResult

WEIGHTS = {"location": 30, "budget": 30, "type": 15, "bedrooms": 15, "amenities": 10}
MIN_SCORE = 60


def inr(amount: int, rent: bool = False) -> str:
    if rent:
        return f"₹{amount:,}/month"
    if amount >= 10_000_000:
        return f"₹{amount / 10_000_000:.2f}".rstrip("0").rstrip(".") + " Cr"
    if amount >= 100_000:
        return f"₹{amount / 100_000:.1f}".rstrip("0").rstrip(".") + " L"
    return f"₹{amount:,}"


def score_property(req: LeadRequirements, p) -> tuple[float, list[str]] | None:
    if p.availability != "available":
        return None
    if req.intent and (p.listing_type == "rent") != (req.intent == "rent"):
        return None
    if req.city and canonical_city(p.city) != canonical_city(req.city):
        return None
    # a stated type is a hard requirement (someone asking for a villa does not want a flat); penthouses count as apartments
    if req.property_type and p.property_type != req.property_type and not (req.property_type == "apartment" and p.property_type == "penthouse"):
        return None

    if req.budget_max and p.price > req.budget_max * 1.2:  # more than 20% over is not a stretch, it is out of range
        return None

    earned, possible, reasons = 0.0, 0, []
    rent = p.listing_type == "rent"
    if req.location or req.city:
        possible += WEIGHTS["location"]
        if req.location and p.location.lower() == req.location.lower():
            earned += WEIGHTS["location"]
            reasons.append(f"In {p.location}, the locality asked for")
        elif req.location:  # no distance data, so another locality earns nothing for location
            reasons.append(f"In {p.location}, {p.city}; not {req.location}")
        else:
            earned += WEIGHTS["location"]
            reasons.append(f"In {p.city}")
    if req.budget_max or req.budget_min:
        possible += WEIGHTS["budget"]
        hi, lo = req.budget_max, req.budget_min
        if hi and p.price > hi * 1.10:
            reasons.append(f"{inr(p.price, rent)} is {round((p.price / hi - 1) * 100)}% over budget")
        elif hi and p.price > hi:
            earned += WEIGHTS["budget"] / 2
            reasons.append(f"{inr(p.price, rent)} is slightly over the {inr(hi, rent)} budget")
        elif lo and p.price < lo * 0.5:
            reasons.append(f"{inr(p.price, rent)} is far below the stated range")
        elif lo and p.price < lo * 0.8:
            earned += WEIGHTS["budget"] / 2
            reasons.append(f"{inr(p.price, rent)} is under the stated range")
        else:
            earned += WEIGHTS["budget"]
            reasons.append(f"{inr(p.price, rent)} fits the budget")
    if req.property_type:
        possible += WEIGHTS["type"]
        earned += WEIGHTS["type"]
    if req.bedrooms:
        possible += WEIGHTS["bedrooms"]
        if p.bedrooms == req.bedrooms:
            earned += WEIGHTS["bedrooms"]
            reasons.append(f"{p.bedrooms} BHK as requested")
        elif p.bedrooms and abs(p.bedrooms - req.bedrooms) == 1:
            earned += WEIGHTS["bedrooms"] / 2
            reasons.append(f"{p.bedrooms} BHK, one off the {req.bedrooms} BHK asked")
    if req.amenities:
        possible += WEIGHTS["amenities"]
        have = {a.lower() for a in p.amenities}
        hit = [a for a in req.amenities if a.lower() in have]
        earned += WEIGHTS["amenities"] * len(hit) / len(req.amenities)
        if hit:
            reasons.append(f"Has {', '.join(hit)}")
        miss = [a for a in req.amenities if a.lower() not in have]
        if miss:
            reasons.append(f"Listing does not mention {', '.join(miss)}")
    if possible == 0:
        return None
    return round(earned / possible * 100, 1), reasons


def match(req: LeadRequirements, properties, limit: int = 5) -> list[MatchResult]:
    # matching without a place, or on a place alone, just lists inventory: ask the customer first
    if not (req.location or req.city) or not (req.budget_max or req.budget_min or req.bedrooms):
        return []
    results = []
    for p in properties:
        scored = score_property(req, p)
        if scored and scored[0] >= MIN_SCORE:
            results.append(MatchResult(property_id=p.id, code=p.code, title=p.title, location=p.location, city=p.city,
                                       price=p.price, listing_type=p.listing_type, bedrooms=p.bedrooms,
                                       score=scored[0], reasons=scored[1]))
    results.sort(key=lambda m: (-m.score, m.price))
    return results[:limit]
