"""Lead Intelligence Agent: customer message -> LeadRequirements.

Two strategies, same contract:
- rules: deterministic regex/gazetteer parser for Indian property enquiries (always available, used in tests).
- llm: structured extraction, then *grounded*: any LLM value that cannot be traced back to the
  message text is dropped, so the agent never invents customer information.
"""

import re

from app.schemas import LeadRequirements

# locality -> city. shortcut: static gazetteer of common localities; extend from imported inventory (known_locations).
GAZETTEER = {
    "Bengaluru": ["Whitefield", "Koramangala", "Indiranagar", "HSR Layout", "Electronic City", "Sarjapur Road", "Hebbal",
                  "Marathahalli", "Bellandur", "JP Nagar", "Jayanagar", "Yelahanka", "Hennur", "Bannerghatta Road",
                  "Rajajinagar", "Malleshwaram", "Kanakapura Road", "Devanahalli", "BTM Layout", "Banashankari"],
    "Chennai": ["OMR", "Velachery", "Anna Nagar", "Adyar", "T Nagar", "Porur", "Sholinganallur", "Tambaram", "Perungudi",
                "Medavakkam", "Pallikaranai", "Guindy", "Nungambakkam", "Thoraipakkam", "ECR"],
    "Hyderabad": ["Gachibowli", "Kondapur", "Madhapur", "Hitech City", "Kokapet", "Kukatpally", "Banjara Hills", "Jubilee Hills"],
    "Pune": ["Hinjewadi", "Baner", "Wakad", "Kharadi", "Viman Nagar", "Hadapsar"],
    "Mumbai": ["Andheri", "Powai", "Thane", "Bandra", "Goregaon", "Navi Mumbai"],
}
CITY_ALIASES = {"bangalore": "Bengaluru", "bengaluru": "Bengaluru", "blr": "Bengaluru", "chennai": "Chennai",
                "madras": "Chennai", "hyderabad": "Hyderabad", "pune": "Pune", "mumbai": "Mumbai", "bombay": "Mumbai"}


def canonical_city(name: str) -> str:
    """'Bangalore', 'bengaluru ' and 'Bengaluru' all compare equal; unknown cities just lose case and spaces."""
    key = name.strip().lower()
    return CITY_ALIASES.get(key, key.title())


TYPE_WORDS = [  # order matters: more specific first
    (r"\bpent\s?house\b", "penthouse"), (r"\brow\s?houses?\b", "row_house"), (r"\bvillas?\b", "villa"),
    (r"\b(independent|individual)\s+(house|home|bungalow)\b|\bbungalow\b", "independent_house"),
    (r"\b(plots?|land|site)\b", "plot"), (r"\bstudio\b|\b1\s?rk\b", "studio"),
    (r"\b(office|shop|commercial|retail space)\b", "commercial"),
    (r"\b(apartment|flat|condo|\d\s?bhk)s?\b", "apartment"),
]
AMENITIES = {
    "gym": r"\bgym\b", "swimming pool": r"\b(swimming\s+)?pool\b", "parking": r"\b(car\s+)?parking\b",
    "clubhouse": r"\bclub\s?house\b", "lift": r"\b(lift|elevator)\b", "security": r"\b(security|gated)\b",
    "power backup": r"\bpower\s+back\s?up\b", "park": r"\b(park|garden|green)\b", "children's play area": r"\bplay\s?(area|ground)\b",
}
EXTRA_PHRASES = [r"\b(fully |semi[- ])?furnished\b", r"near (the )?metro", r"near (a |the )?school", r"east[- ]facing", r"north[- ]facing", r"vastu", r"pet[- ]friendly",
                 r"ready[- ]to[- ]move", r"under construction", r"gated community", r"(high|top) floor", r"ground floor",
                 r"near (my )?office", r"balcony", r"servant room", r"near (the )?(it park|tech park)"]
NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "single": 1, "double": 2}
NOT_NAMES = {"looking", "interested", "searching", "planning", "a", "an", "the", "not", "from", "in", "at", "here", "back",
             "available", "fine", "ok", "okay", "good", "also", "very", "currently", "just", "still", "moving", "relocating"}
UNIT = r"(lakhs?|lacs?|lac|l\b|cr\b|crores?|crs?|k\b|thousand)"


def _amount(num: str, unit: str | None) -> int:
    n = float(num.replace(",", ""))
    u = (unit or "").lower()
    if u.startswith(("cr", "crore")):
        return int(n * 10_000_000)
    if u.startswith(("lak", "lac", "l")):
        return int(n * 100_000)
    if u in ("k", "thousand"):
        return int(n * 1_000)
    return int(n)


def parse_budget(text: str) -> tuple[int | None, int | None]:
    t = text.lower().replace("₹", " rs ")
    # range sharing a unit: "60-80 lakhs", "1 to 1.5 cr", "between 70 and 90 lakh"
    m = re.search(rf"(\d+(?:\.\d+)?)\s*(?:-|to|and)\s*(\d+(?:\.\d+)?)\s*{UNIT}", t)
    if m:
        return _amount(m.group(1), m.group(3)), _amount(m.group(2), m.group(3))
    amounts = [(_amount(a, u), mm.start()) for mm in re.finditer(rf"(\d+(?:\.\d+)?)\s*{UNIT}", t) for a, u in [mm.groups()]]
    if not amounts:  # bare rupee figures: "rs 45,000", "budget 8500000"
        amounts = [(_amount(mm.group(1), None), mm.start())
                   for mm in re.finditer(r"(?:rs\.?|inr|budget(?: is)?(?: of)?)\s*(\d[\d,]{3,})", t)]
    amounts = [(a, pos) for a, pos in amounts if a >= 1000]
    if not amounts:
        return None, None
    if len(amounts) >= 2:
        lo, hi = sorted(a for a, _ in amounts[:2])
        return lo, hi
    value, pos = amounts[0]
    before = t[max(0, pos - 25):pos]
    if re.search(r"(above|over|minimum|min|at least|starting)\s*(rs)?\s*$", before):
        return value, None
    return None, value  # "under 1 cr", "budget 80 lakhs", "upto 30k": a ceiling


def _find_location(text: str, known: dict[str, str]) -> tuple[str | None, str | None]:
    low = text.lower()
    for loc in sorted(known, key=len, reverse=True):
        if re.search(rf"\b{re.escape(loc.lower())}\b", low):
            return loc, known[loc]
    return None, None


def extract_rules(text: str, sender_phone: str | None = None, known_locations: dict[str, str] | None = None) -> LeadRequirements:
    t = " ".join(text.split())
    low = t.lower()
    known = {loc: city for city, locs in GAZETTEER.items() for loc in locs}
    known.update(known_locations or {})
    r = LeadRequirements()

    m = re.search(r"\b(?:my name is|this is|i am|i'm|im)\s+([A-Za-z][a-z]+(?:\s+[A-Z][a-z]+)?)", t, re.I)
    if m and m.group(1).split()[0].lower() not in NOT_NAMES:
        words = m.group(1).split()
        # a surname only counts when the customer capitalised it ("I am Rahul and..." is not "Rahul And")
        keep = words[:1] + [w for w in words[1:] if w[0].isupper() and w.lower() not in NOT_NAMES | {"and", "with", "for"}]
        r.name = " ".join(w.capitalize() for w in keep)

    m = re.search(r"(?:\+?91[\s-]?)?\b([6-9]\d{9})\b", t)
    r.phone = m.group(1) if m else (sender_phone or None)

    r.location, r.city = _find_location(t, known)
    for alias, city in CITY_ALIASES.items():
        if re.search(rf"\b{alias}\b", low):
            r.city = city
            break

    for pattern, kind in TYPE_WORDS:
        if re.search(pattern, low):
            r.property_type = kind
            break

    m = re.search(r"\b(\d)\s*-?\s*(?:bhk|bed\s?rooms?|bedrooms?|beds?|br)\b", low) or \
        re.search(r"\b(one|two|three|four|five|single|double)\s*-?\s*(?:bhk|bed\s?rooms?|bedrooms?)\b", low)
    if m:
        r.bedrooms = int(m.group(1)) if m.group(1).isdigit() else NUM_WORDS[m.group(1)]

    r.budget_min, r.budget_max = parse_budget(t)

    if re.search(r"\b(rent|rental|renting|lease|tenant|per month|/month|monthly|p\.?m\.?|kiraye?|kiraya)\b", low):
        r.intent = "rent"
    elif re.search(r"\b(buy|buying|purchase|purchasing|invest|investment|own|resale|home loan|kharid\w*)\b", low):
        r.intent = "buy"

    r.amenities = [name for name, pat in AMENITIES.items() if re.search(pat, low)]

    timeline_patterns = [  # negations first: "nothing urgent" must not read as urgent
        (r"\b(just (exploring|looking|checking)|no hurry|not urgent|nothing urgent|no rush)\b", lambda m: "exploring"),
        (r"\b(immediately|asap|urgent(ly)?|right away|this week(end)?)\b", lambda m: "immediate"),
        (r"\b(within|in|next)\s+(\d+|one|two|three|six)\s+(days?|weeks?|months?)\b", lambda m: f"within {m.group(2)} {m.group(3)}"),
        (r"\bnext month\b", lambda m: "next month"), (r"\bthis month\b", lambda m: "this month"),
        (r"\bnext year\b", lambda m: "next year"),
        (r"\bby\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", lambda m: f"by {m.group(1).capitalize()}"),
    ]
    for pattern, fmt in timeline_patterns:
        m = re.search(pattern, low)
        if m:
            r.timeline = fmt(m)
            break

    extras = [re.search(p, low).group(0) for p in EXTRA_PHRASES if re.search(p, low)]
    r.additional_requirements = ", ".join(extras) or None
    return r


LLM_SYSTEM = """You extract real estate requirements from an Indian property buyer's or tenant's WhatsApp message.
Return JSON with keys: name, phone, location, city, property_type (apartment|villa|independent_house|plot|studio|penthouse|row_house|commercial),
bedrooms (int), budget_min (INR integer), budget_max (INR integer), intent (buy|rent), amenities (list), timeline, additional_requirements.
Convert lakh = 100000 and crore = 10000000. A single budget figure is budget_max; set budget_min only for a range or an
explicit minimum. Use null for anything the customer did not state. Never guess."""


_NUM_WORD = {v: k for k, v in NUM_WORDS.items() if k not in ("single", "double")}


def _grounded(value: str | None, text: str) -> bool:
    return bool(value) and all(tok in text.lower() for tok in value.lower().split()[:2])


def merge_llm(llm: dict, rules: LeadRequirements, text: str) -> LeadRequirements:
    """LLM fills gaps; values it cannot ground in the text are discarded."""
    try:
        cand = LeadRequirements.model_validate({k: v for k, v in llm.items() if v not in ("", [], None)})
    except Exception:
        return rules
    out = rules.model_copy()
    if not out.name and _grounded(cand.name, text):
        out.name = cand.name
    if not out.location and _grounded(cand.location, text):
        out.location = cand.location
    for f in ("property_type", "bedrooms", "budget_min", "budget_max", "intent", "timeline", "city"):
        if getattr(out, f) is None and getattr(cand, f) is not None:
            # numbers must appear in the text in some form
            if f in ("budget_min", "budget_max", "bedrooms") and not re.search(r"\d", text):
                continue
            # a bedroom count the customer never wrote ("studio" -> 1) is a guess
            if f == "bedrooms" and not re.search(rf"\b({cand.bedrooms}|{_NUM_WORD.get(cand.bedrooms, '#')})\s*-?\s*(bhk|bed|br\b)", text.lower()):
                continue
            setattr(out, f, getattr(cand, f))
    # "budget 1.25 cr" is a ceiling: a minimum equal to the maximum was invented, not stated
    if out.budget_min is not None and out.budget_min == out.budget_max and rules.budget_min is None:
        out.budget_min = None
    # LLM amenities are kept only when they name one we match on, in our own words ("pool" -> "swimming pool")
    llm_amenities = {name for a in cand.amenities for name, pat in AMENITIES.items() if re.search(pat, a.lower())}
    out.amenities = sorted(set(out.amenities) | {a for a in llm_amenities if re.search(AMENITIES[a], text.lower())})
    if not out.additional_requirements and cand.additional_requirements:
        out.additional_requirements = cand.additional_requirements
    return out
