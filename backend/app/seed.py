"""Local demo data. Everything created here has is_demo=True and is labelled 'Demo' in the UI.

Run: python -m app.seed   (idempotent; skips anything that already exists)
"""

import os

from app.core.database import SessionLocal, init_db
from app.core.security import hash_password
from app.models import Agency, Lead, Property, User
from app.services import pipeline

PROPS = [
    # title, location, city, type, listing, price, bed, bath, sqft, amenities, furnishing
    ("Palmgrove Residency, Tower B", "Whitefield", "Bengaluru", "apartment", "sale", 9_200_000, 2, 2, 1180, ["gym", "swimming pool", "clubhouse", "parking", "lift", "security", "power backup"], "semi_furnished"),
    ("Palmgrove Residency, Tower D", "Whitefield", "Bengaluru", "apartment", "sale", 14_800_000, 3, 3, 1640, ["gym", "swimming pool", "clubhouse", "parking", "lift", "security", "power backup"], "unfurnished"),
    ("Lakeview Court", "Sarjapur Road", "Bengaluru", "apartment", "sale", 7_600_000, 2, 2, 1090, ["parking", "lift", "security", "children's play area"], "unfurnished"),
    ("Cedar Lane Homes", "Koramangala", "Bengaluru", "apartment", "sale", 25_500_000, 3, 3, 1850, ["gym", "parking", "lift", "security", "power backup"], "semi_furnished"),
    ("Northpoint Enclave", "Hebbal", "Bengaluru", "apartment", "sale", 16_200_000, 3, 3, 1720, ["gym", "swimming pool", "clubhouse", "parking", "lift", "park"], "unfurnished"),
    ("Techview Apartments", "Electronic City", "Bengaluru", "apartment", "sale", 5_800_000, 2, 2, 1020, ["parking", "lift", "security", "power backup"], "unfurnished"),
    ("Banyan Plots, Phase 2", "Devanahalli", "Bengaluru", "plot", "sale", 4_500_000, None, None, 1500, ["security", "park"], None),
    ("Garden Villa 14", "Sarjapur Road", "Bengaluru", "villa", "sale", 32_000_000, 4, 4, 3400, ["clubhouse", "swimming pool", "park", "security", "parking"], "semi_furnished"),
    ("Sector 2 Flat", "HSR Layout", "Bengaluru", "apartment", "rent", 42_000, 2, 2, 1150, ["parking", "lift", "security", "power backup"], "semi_furnished"),
    ("12th Main Residence", "Indiranagar", "Bengaluru", "independent_house", "rent", 78_000, 3, 3, 2100, ["parking", "park"], "furnished"),
    ("Phoenix Heights", "Whitefield", "Bengaluru", "apartment", "rent", 35_000, 2, 2, 1100, ["gym", "swimming pool", "parking", "lift"], "semi_furnished"),
    ("Coastline Towers", "OMR", "Chennai", "apartment", "sale", 7_200_000, 2, 2, 1060, ["gym", "parking", "lift", "security", "power backup"], "unfurnished"),
    ("Velachery Grand", "Velachery", "Chennai", "apartment", "sale", 12_500_000, 3, 3, 1480, ["gym", "swimming pool", "parking", "lift", "security"], "semi_furnished"),
    ("Second Avenue Residences", "Anna Nagar", "Chennai", "apartment", "sale", 21_000_000, 3, 3, 1750, ["parking", "lift", "security", "power backup"], "unfurnished"),
    ("Riverside Flat", "Adyar", "Chennai", "apartment", "rent", 65_000, 3, 3, 1600, ["parking", "lift", "security"], "furnished"),
    ("Porur Greens", "Porur", "Chennai", "apartment", "sale", 6_200_000, 2, 2, 980, ["parking", "lift", "children's play area"], "unfurnished"),
    ("Seashell Villa", "ECR", "Chennai", "villa", "sale", 32_000_000, 4, 4, 3600, ["swimming pool", "parking", "park", "security"], "furnished"),
    ("Shoreline 2BHK", "Sholinganallur", "Chennai", "apartment", "rent", 26_000, 2, 2, 1050, ["parking", "lift", "security", "gym"], "semi_furnished"),
    ("Palmgrove Residency, Tower A", "Whitefield", "Bengaluru", "apartment", "sale", 8_900_000, 2, 2, 1150, ["gym", "parking", "lift"], "unfurnished"),
]
CODES = {"Bengaluru": "BLR", "Chennai": "MAA"}

MESSAGES = [  # (phone, profile name, message): fictional customers
    ("919800000001", "Priya", "Hi, I'm Priya. Looking to buy a 2BHK in Whitefield, budget around 95 lakhs. Need gym and parking. Want to move within 3 months."),
    ("919800000002", None, "Need a 3 bhk flat for rent in Adyar, chennai. Upto 70k per month. Furnished preferred, near school."),
    ("919800000003", "Rahul Menon", "Hello, this is Rahul. Interested in villas on Sarjapur Road, budget 3 to 3.5 cr. Can I do a site visit this weekend?"),
    ("919800000004", None, "hi just exploring options for an apartment in Chennai, nothing urgent"),
    ("919800000005", "Anita", "My name is Anita. Want to purchase a 2 BHK in Electronic City under 50 lakhs. Ready to move."),
    ("919800000006", None, "Hello"),
]


def run():
    init_db()
    db = SessionLocal()
    try:
        if not db.query(User).count():
            db.add(User(name="Demo Admin", email=os.getenv("DEMO_ADMIN_EMAIL", "admin@propwise.test"),
                        password_hash=hash_password(os.getenv("DEMO_ADMIN_PASSWORD", "propwise-demo")), role="admin"))
        if not db.query(Agency).count():
            db.add(Agency(name="PropWise Demo Realty", primary_city="Bengaluru", cities=["Bengaluru", "Chennai"],
                          reply_signature="- PropWise Demo Realty"))
        counters: dict[str, int] = {}
        for t, loc, city, kind, listing, price, bed, bath, sqft, amen, furn in PROPS:
            counters[city] = counters.get(city, 0) + 1
            code = f"PW-{CODES[city]}-{counters[city]:03d}"
            if db.query(Property).filter_by(code=code).first():
                continue
            db.add(Property(code=code, title=t, location=loc, city=city, property_type=kind, listing_type=listing, price=price,
                            bedrooms=bed, bathrooms=bath, area_sqft=sqft, amenities=amen, furnishing=furn, is_demo=True,
                            description=f"Demo listing: {bed or ''}{' BHK ' if bed else ''}{kind.replace('_', ' ')} in {loc}, {city}. "
                                        f"{sqft} sq ft.", contact_name="Demo Owner"))
        db.commit()
        for phone, name, text in MESSAGES:
            if db.query(Lead).filter_by(phone=phone).first():
                continue
            out = pipeline.process_inbound(db, phone, text, "text", name, simulated=True)
            db.get(Lead, out["lead_id"]).is_demo = True
            db.commit()
        print(f"Seeded: {db.query(Property).count()} properties, {db.query(Lead).count()} leads")
    finally:
        db.close()


if __name__ == "__main__":
    run()
