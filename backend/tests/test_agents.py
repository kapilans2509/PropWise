"""Deterministic agent tests (rules mode, no network)."""

from types import SimpleNamespace as P

import pytest

from app.agents.documents import LEGAL_NOTE, answer, bm25, chunk, extract_facts
from app.agents.extraction import extract_rules, merge_llm, parse_budget
from app.agents.matching import inr, match
from app.agents.qualification import qualify
from app.agents.response import template_reply, unsupported_claims
from app.schemas import LeadRequirements, MatchResult, Qualification


@pytest.mark.parametrize("text,expected", [
    ("budget 80 lakhs", (None, 8_000_000)),
    ("between 60-80 lakhs", (6_000_000, 8_000_000)),
    ("1 to 1.5 cr", (10_000_000, 15_000_000)),
    ("under 1.2 crore", (None, 12_000_000)),
    ("upto 30k per month", (None, 30_000)),
    ("rent ₹45,000", (None, 45_000)),
    ("above 2 cr", (20_000_000, None)),
    ("3 bhk in Whitefield", (None, None)),
])
def test_budget_parsing(text, expected):
    assert parse_budget(text) == expected


def test_extracts_full_enquiry():
    r = extract_rules("Hi I'm Priya. Looking to buy a 2BHK flat in Whitefield, budget 95 lakhs, need gym and parking, within 3 months",
                      sender_phone="919800000001")
    assert (r.name, r.location, r.city, r.property_type, r.bedrooms, r.budget_max, r.intent, r.timeline) == \
           ("Priya", "Whitefield", "Bengaluru", "apartment", 2, 9_500_000, "buy", "within 3 months")
    assert set(r.amenities) == {"gym", "parking"}
    assert r.phone == "919800000001"


def test_never_invents_missing_fields():
    r = extract_rules("Hello, is anyone there?")
    assert r.model_dump(exclude_none=True) == {"amenities": []}


def test_llm_guesses_are_dropped():
    text = "Studio on rent near Electronic City, budget 1.25 crore, pool zaroori"
    rules = extract_rules(text)
    merged = merge_llm({"bedrooms": 1, "budget_min": 12_500_000, "budget_max": 12_500_000, "amenities": ["pool", "furnished"]}, rules, text)
    assert merged.bedrooms is None            # "studio" never said 1
    assert merged.budget_min is None and merged.budget_max == 12_500_000  # one figure is a ceiling
    assert merged.amenities == ["swimming pool"]  # mapped to our word; "furnished" was never said
    range_text = "3 bhk between 1.1 and 1.3 cr"
    kept = merge_llm({"budget_min": 11_000_000, "budget_max": 13_000_000, "bedrooms": 3}, extract_rules(range_text), range_text)
    assert (kept.budget_min, kept.budget_max, kept.bedrooms) == (11_000_000, 13_000_000, 3)


def test_name_not_confused_with_verbs():
    assert extract_rules("I am looking for a villa").name is None
    assert extract_rules("I am Rahul and I need a flat").name == "Rahul"


def test_negated_urgency_is_not_urgent():
    assert extract_rules("apartment in Chennai, nothing urgent").timeline == "exploring"


def test_llm_values_must_be_grounded():
    rules = extract_rules("need a flat in HSR Layout")
    merged = merge_llm({"name": "Vikram", "location": "Koramangala", "budget_max": 9_000_000}, rules, "need a flat in HSR Layout")
    assert merged.name is None and merged.location == "HSR Layout" and merged.budget_max is None


def test_qualification_statuses():
    full = LeadRequirements(location="Whitefield", budget_max=9_000_000, bedrooms=2, intent="buy")
    assert qualify(full).status == "qualified"
    assert qualify(full.model_copy(update={"timeline": "immediate"})).status == "high_intent"
    assert qualify(full, "can we do a site visit on saturday?").status == "high_intent"
    assert qualify(LeadRequirements(location="Whitefield")).status == "follow_up"
    assert qualify(LeadRequirements()).status == "new"
    assert qualify(full, "not interested anymore").status == "not_suitable"
    assert qualify(LeadRequirements(city="Delhi", budget_max=1), "", ["Bengaluru"]).status == "not_suitable"
    q = qualify(LeadRequirements(location="Whitefield"))
    assert q.reasons and "budget" in q.missing_fields


def test_city_spellings_are_the_same_city():
    full = LeadRequirements(city="Bengaluru", location="Whitefield", budget_max=9_000_000, bedrooms=2, intent="buy")
    assert qualify(full, "", ["Bangalore", " chennai "]).status == "qualified"  # was not_suitable
    assert qualify(full.model_copy(update={"city": "Delhi"}), "", ["Bangalore"]).status == "not_suitable"
    assert [m.title for m in match(full, [_prop(title="spelled differently", city="Bangalore")])] == ["spelled differently"]


def _prop(**kw):
    base = dict(id=1, code="PW-BLR-001", title="T", location="Whitefield", city="Bengaluru", property_type="apartment",
                listing_type="sale", price=9_000_000, bedrooms=2, amenities=[], availability="available")
    return P(**(base | kw))


def test_matching_ranks_and_filters():
    req = LeadRequirements(location="Whitefield", city="Bengaluru", bedrooms=2, budget_max=9_500_000, intent="buy", property_type="apartment")
    props = [_prop(id=1, title="exact"), _prop(id=2, title="over", price=13_000_000), _prop(id=3, title="sold", availability="sold"),
             _prop(id=4, title="rent", listing_type="rent", price=40_000), _prop(id=5, title="villa", property_type="villa"),
             _prop(id=6, title="other area", location="HSR Layout"), _prop(id=7, title="chennai", city="Chennai")]
    titles = [m.title for m in match(req, props)]
    assert titles[0] == "exact"
    assert not {"sold", "rent", "villa", "chennai", "over"} & set(titles)
    assert all(m.reasons for m in match(req, props))


def test_matching_only_returns_db_properties():
    assert match(LeadRequirements(location="Whitefield", budget_max=1), []) == []


def test_inr_format():
    assert (inr(9_200_000), inr(25_500_000), inr(42_000, rent=True)) == ("₹92 L", "₹2.55 Cr", "₹42,000/month")


M = MatchResult(property_id=1, code="PW-BLR-001", title="Palm Tower", location="Whitefield", city="Bengaluru",
                price=9_200_000, listing_type="sale", bedrooms=2, score=90, reasons=[])


def test_template_reply_mentions_only_matches_and_suggests_visit():
    req = LeadRequirements(name="Priya Rao", location="Whitefield", bedrooms=2)
    text = template_reply(req, Qualification(status="qualified", reasons=["x"]), [M], "- Team")
    assert text.startswith("Hi Priya,") and "Palm Tower" in text and "₹92 L" in text and "site visit" in text
    assert unsupported_claims(text, [M]) == []


def test_template_asks_for_missing_info_without_matches():
    text = template_reply(LeadRequirements(), Qualification(status="new", reasons=["x"], missing_fields=["budget"]), [], None)
    assert "budget" in text and "₹" not in text


def test_opt_out_gets_closing_not_questions():
    msg = "Not interested anymore, please stop messaging"
    q = qualify(extract_rules(msg), msg)
    text = template_reply(LeadRequirements(), q, [M], None)
    assert "won't message you again" in text and "?" not in text and "Palm Tower" not in text


def test_unsupported_claims_detected():
    assert unsupported_claims("Palm Tower at ₹85 L, best price guaranteed!", [M])
    assert unsupported_claims("See PW-BLR-999 today", [M])
    assert unsupported_claims("Palm Tower is ₹92 L.", [M]) == []


def test_documents_cite_and_refuse_legal_claims():
    pages = [(1, "Palmgrove Residency brochure. RERA No: PRM/KA/RERA/1251/446/PR/171014/000123. Possession Dec 2027."),
             (2, "Clubhouse with gym and pool. Each 2 BHK unit is 1180 sq ft super built-up area.")]
    chunks = [P(text=t, page=p, document_id=1) for p, t in chunk(pages)]
    facts = extract_facts(" ".join(t for _, t in pages))
    assert "1180" in facts["carpet_or_super_area"] and facts["possession"] == ["Dec 2027"]
    hits = [(s, c, "brochure.pdf") for s, c in bm25("what is the area of a 2 bhk unit", chunks)]
    res, _ = answer("what is the area of a 2 bhk unit", hits)
    assert res["answered"] and "1180" in res["answer"]
    res, _ = answer("is the title clear?", [])
    assert not res["answered"] and LEGAL_NOTE in res["missing"]
