import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="propwise-test-")
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_tmp}/test.db", "UPLOAD_DIR": f"{_tmp}/uploads", "LLM_PROVIDER": "rules",
    "WHATSAPP_ACCESS_TOKEN": "", "WHATSAPP_PHONE_NUMBER_ID": "", "WHATSAPP_APP_SECRET": "test-secret",
    "WHATSAPP_VERIFY_TOKEN": "verify-me", "RATE_LIMIT_PER_MINUTE": "100000", "GOOGLE_REFRESH_TOKEN": "",
    "APP_ENV": "test",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

PROPS = [
    dict(title="Palm Tower B", location="Whitefield", city="Bengaluru", property_type="apartment", price=9_200_000, bedrooms=2, amenities=["gym", "parking"]),
    dict(title="Palm Tower D", location="Whitefield", city="Bengaluru", property_type="apartment", price=14_800_000, bedrooms=3, amenities=["gym"]),
    dict(title="Lakeview", location="Sarjapur Road", city="Bengaluru", property_type="apartment", price=7_600_000, bedrooms=2),
    dict(title="Garden Villa", location="Sarjapur Road", city="Bengaluru", property_type="villa", price=32_000_000, bedrooms=4),
    dict(title="HSR Rental", location="HSR Layout", city="Bengaluru", property_type="apartment", listing_type="rent", price=42_000, bedrooms=2),
    dict(title="Sold Flat", location="Whitefield", city="Bengaluru", property_type="apartment", price=9_000_000, bedrooms=2, availability="sold"),
    dict(title="Adyar Rental", location="Adyar", city="Chennai", property_type="apartment", listing_type="rent", price=65_000, bedrooms=3),
]


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with TestClient(app) as c:
        r = c.post("/api/auth/register", json={"name": "Asha Admin", "email": "admin@example.com", "password": "password123"})
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"
        yield c


@pytest.fixture()
def seeded(client):
    ids = [client.post("/api/properties", json=p).json()["id"] for p in PROPS]
    client.put("/api/onboarding/agency", json={"name": "Test Realty", "cities": ["Bengaluru", "Chennai"], "reply_signature": "- Test Realty"})
    return client, ids
