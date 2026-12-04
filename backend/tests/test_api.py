import hashlib
import hmac
import json


def sign(body: bytes) -> dict:
    return {"X-Hub-Signature-256": "sha256=" + hmac.new(b"test-secret", body, hashlib.sha256).hexdigest(),
            "Content-Type": "application/json"}


def wa_payload(msg_id="wamid.1", phone="919811111111", text="Hi I'm Kiran, want to buy a 2BHK in Whitefield under 95 lakhs, need gym",
               kind="text"):
    msg = {"id": msg_id, "from": phone, "type": kind}
    if kind == "text":
        msg["text"] = {"body": text}
    return {"entry": [{"changes": [{"value": {"contacts": [{"wa_id": phone, "profile": {"name": "Kiran K"}}], "messages": [msg]}}]}]}


def post_webhook(c, payload):
    body = json.dumps(payload).encode()
    return c.post("/api/whatsapp/webhook", content=body, headers=sign(body))


# ---------- auth ----------
def test_auth_required(client):
    assert client.get("/api/leads", headers={"Authorization": ""}).status_code == 401


def test_registration_closes_after_first_admin(client):
    r = client.post("/api/auth/register", json={"name": "X", "email": "x@example.com", "password": "password123"})
    assert r.status_code == 403


def test_login_and_broker_permissions(client):
    assert client.post("/api/users", json={"name": "Bo", "email": "bo@example.com", "password": "password123"}).status_code == 201
    assert client.post("/api/auth/login", json={"email": "bo@example.com", "password": "wrong-pass"}).status_code == 401
    tok = client.post("/api/auth/login", json={"email": "bo@example.com", "password": "password123"}).json()["access_token"]
    broker = {"Authorization": f"Bearer {tok}"}
    assert client.get("/api/audit-logs", headers=broker).status_code == 403
    admin_id = client.get("/api/auth/me").json()["id"]
    lead = client.post("/api/leads", json={"name": "Mine", "assigned_to_id": admin_id}).json()
    assert client.get(f"/api/leads/{lead['id']}", headers=broker).status_code == 404  # another broker's lead


# ---------- leads ----------
def test_lead_crud_and_filters(client):
    r = client.post("/api/leads", json={"name": "Meena", "phone": "919822222222", "location": "HSR Layout", "budget_max": 8_000_000, "status": "qualified"})
    assert r.status_code == 201
    lid = r.json()["id"]
    assert client.post("/api/leads", json={"phone": "919822222222"}).status_code == 409
    client.post("/api/leads", json={"name": "Other", "location": "Adyar", "budget_max": 30_000_000})
    assert [l["name"] for l in client.get("/api/leads", params={"q": "meena"}).json()] == ["Meena"]
    assert [l["name"] for l in client.get("/api/leads", params={"status": "qualified"}).json()] == ["Meena"]
    assert [l["name"] for l in client.get("/api/leads", params={"location": "adyar"}).json()] == ["Other"]
    assert [l["name"] for l in client.get("/api/leads", params={"budget_max": 10_000_000}).json()] == ["Meena"]
    assert client.patch(f"/api/leads/{lid}", json={"status": "converted"}).json()["converted_at"]
    assert client.post(f"/api/leads/{lid}/notes", json={"body": "Called, wants east facing"}).status_code == 201
    assert len(client.get(f"/api/leads/{lid}").json()["notes"]) == 1
    assert client.patch(f"/api/leads/{lid}", json={"bedrooms": 50}).status_code == 422
    assert client.delete(f"/api/leads/{lid}").status_code == 204
    assert client.get(f"/api/leads/{lid}").status_code == 404


# ---------- properties ----------
def test_property_crud_and_filters(seeded):
    c, ids = seeded
    p = c.get(f"/api/properties/{ids[0]}").json()
    assert p["code"] == "PW-BLR-001"
    assert c.post("/api/properties", json={"title": "Bad", "location": "X", "city": "Y", "property_type": "castle", "price": 1}).status_code == 422
    assert c.post("/api/properties", json={"title": "Bad", "location": "X", "city": "Y", "property_type": "villa", "price": -5}).status_code == 422
    assert {x["title"] for x in c.get("/api/properties", params={"location": "sarjapur", "max_price": 10_000_000}).json()} == {"Lakeview"}
    assert c.patch(f"/api/properties/{ids[0]}", json={"availability": "on_hold"}).json()["availability"] == "on_hold"
    assert c.delete(f"/api/properties/{ids[0]}").status_code == 204
    assert c.get(f"/api/properties/{ids[0]}").status_code == 404


def test_property_csv_import_reports_bad_rows(client):
    csv = ("title,location,city,property_type,listing_type,price,bedrooms,amenities\n"
           "Good One,Whitefield,Bengaluru,apartment,sale,9000000,2,gym|parking\n"
           "Bad One,Whitefield,Bengaluru,castle,sale,abc,2,\n")
    r = client.post("/api/properties/import", files={"file": ("p.csv", csv, "text/csv")}).json()
    assert r["created"] == 1 and r["errors"][0]["row"] == 3
    assert client.get("/api/properties").json()[0]["amenities"] == ["gym", "parking"]


# ---------- AI endpoints ----------
def test_qualify_match_generate(seeded):
    c, _ = seeded
    lid = c.post("/api/leads", json={"phone": "919833333333"}).json()["id"]
    r = c.post("/api/agents/qualify", json={"lead_id": lid, "message": "Want to buy 2 bhk in Whitefield, budget 95 lakhs, asap"}).json()
    assert r["qualification"]["status"] == "high_intent" and r["qualification"]["reasons"]
    m = c.post("/api/agents/match", json={"lead_id": lid}).json()["matches"]
    assert m[0]["title"] == "Palm Tower B" and "Sold Flat" not in [x["title"] for x in m]
    g = c.post("/api/agents/generate-response", json={"lead_id": lid}).json()
    assert "Palm Tower B" in g["draft"] and g["approval_id"]
    assert c.post("/api/agents/qualify", json={}).status_code == 422
    assert c.post("/api/agents/match", json={"lead_id": 9999}).status_code == 404
    runs = c.get("/api/agents/executions", params={"lead_id": lid}).json()
    assert {"lead_intelligence", "lead_qualification", "property_matching", "whatsapp_response"} <= {x["agent"] for x in runs}


# ---------- WhatsApp ----------
def test_webhook_verification(client):
    ok = client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"})
    assert bad.status_code == 403


def test_webhook_rejects_bad_signature(client):
    body = json.dumps(wa_payload()).encode()
    r = client.post("/api/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=00", "Content-Type": "application/json"})
    assert r.status_code == 401


def test_inbound_to_approval_to_simulated_send(seeded):
    c, _ = seeded
    assert post_webhook(c, wa_payload()).json() == {"processed": 1, "duplicates": 0}
    lead = c.get("/api/leads", params={"q": "919811111111"}).json()[0]
    assert (lead["name"], lead["location"], lead["bedrooms"], lead["budget_max"], lead["status"]) == ("Kiran", "Whitefield", 2, 9_500_000, "qualified")
    [approval] = c.get("/api/approvals").json()
    assert "Palm Tower B" in approval["draft"]

    r = c.post(f"/api/approvals/{approval['id']}/approve", json={"text": "Hi Kiran, Palm Tower B in Whitefield is ₹92 L. Visit Saturday?"})
    assert r.json()["status"] == "simulated"  # no Meta credentials in tests: never 'sent' or 'delivered'
    msgs = c.get(f"/api/whatsapp/conversations/{lead['id']}/messages").json()
    assert [(m["direction"], m["status"]) for m in msgs] == [("in", "received"), ("out", "simulated")]
    assert msgs[1]["body"].startswith("Hi Kiran, Palm Tower B")
    assert c.post(f"/api/approvals/{approval['id']}/approve").status_code == 409  # cannot approve twice
    assert c.get(f"/api/leads/{lead['id']}").json()["first_response_at"]
    actions = [a["action"] for a in c.get("/api/audit-logs").json()]
    assert "approval.approve" in actions


def test_duplicate_webhook_processed_once(seeded):
    c, _ = seeded
    post_webhook(c, wa_payload("wamid.dup"))
    assert post_webhook(c, wa_payload("wamid.dup")).json() == {"processed": 0, "duplicates": 1}
    assert len(c.get("/api/approvals").json()) == 1
    lead = c.get("/api/leads").json()[0]
    assert len(c.get(f"/api/whatsapp/conversations/{lead['id']}/messages").json()) == 1


def test_unsupported_message_type(seeded):
    c, _ = seeded
    assert post_webhook(c, wa_payload("wamid.img", kind="image")).json()["processed"] == 1
    lead = c.get("/api/leads").json()[0]
    [msg] = c.get(f"/api/whatsapp/conversations/{lead['id']}/messages").json()
    assert msg["msg_type"] == "image" and "not supported" in msg["body"]
    assert "type out" in c.get("/api/approvals").json()[0]["draft"]


def test_status_webhook_updates_delivery_in_order(seeded):
    c, _ = seeded
    from app.core.database import SessionLocal
    from app.models import Message
    post_webhook(c, wa_payload("wamid.in"))
    db = SessionLocal()
    conv_id = db.query(Message).first().conversation_id
    db.add(Message(conversation_id=conv_id, direction="out", body="x", provider_message_id="wamid.out", status="accepted"))
    db.commit()
    status = lambda s: {"entry": [{"changes": [{"value": {"statuses": [{"id": "wamid.out", "status": s}]}}]}]}  # noqa: E731
    post_webhook(c, status("delivered"))
    post_webhook(c, status("sent"))  # late 'sent' must not downgrade 'delivered'
    db.expire_all()
    assert db.query(Message).filter_by(provider_message_id="wamid.out").one().status == "delivered"
    db.close()


def test_reject_and_simulate(seeded):
    c, _ = seeded
    r = c.post("/api/whatsapp/simulate", json={"phone": "+919844444444", "text": "3 bhk for rent in Adyar upto 70k"}).json()
    assert r["simulated"] and r["status"] == "qualified"
    rej = c.post(f"/api/approvals/{r['approval_id']}/reject", json={"reason": "will call instead"}).json()
    assert rej["status"] == "rejected"
    assert c.get("/api/approvals").json() == []
    assert c.post("/api/whatsapp/simulate", json={"phone": "abc", "text": "x"}).status_code == 422


# ---------- follow-ups, visits, documents, analytics ----------
def test_follow_ups_prevent_duplicates(seeded):
    c, ids = seeded
    lid = c.post("/api/leads", json={"name": "F", "location": "Whitefield", "bedrooms": 2}).json()["id"]
    f = c.post("/api/follow-ups", json={"lead_id": lid, "due_at": "2030-01-10T10:00:00Z"})
    assert f.status_code == 201
    assert c.post("/api/follow-ups", json={"lead_id": lid, "due_at": "2030-01-10T15:00:00Z"}).status_code == 409
    d = c.post(f"/api/follow-ups/{f.json()['id']}/draft").json()
    assert d["draft"].startswith("Hi F,")
    assert c.post(f"/api/follow-ups/{f.json()['id']}/complete").json()["status"] == "done"
    v = c.post("/api/site-visits", json={"lead_id": lid, "property_id": ids[0], "scheduled_at": "2030-01-11T11:00:00Z"})
    assert v.status_code == 201 and v.json()["calendar_provider"] == "local"
    assert c.post("/api/site-visits", json={"lead_id": lid, "property_id": ids[5], "scheduled_at": "2030-01-11T11:00:00Z"}).status_code == 409


def test_document_upload_validation_and_query(seeded):
    c, ids = seeded
    text = b"Palm Tower B brochure.\n\nEach 2 BHK is 1180 sq ft. Possession Dec 2027. Amenities: gym, pool, clubhouse."
    r = c.post("/api/documents/upload", files={"file": ("brochure.txt", text, "text/plain")}, data={"doc_type": "brochure", "property_id": ids[0]})
    assert r.status_code == 201 and r.json()["extracted"]["possession"] == ["Dec 2027"]
    assert c.post("/api/documents/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")}).status_code == 415
    assert c.post("/api/documents/upload", files={"file": ("fake.pdf", b"not a pdf", "application/pdf")}).status_code == 415
    q = c.post("/api/documents/query", json={"question": "When is possession?"}).json()
    assert q["answered"] and "Dec 2027" in q["answer"] and q["citations"][0]["filename"] == "brochure.txt"
    legal = c.post("/api/documents/query", json={"question": "Is the title clear and verified?"}).json()
    assert any("not a legal verification" in m for m in legal["missing"])


def test_analytics_come_from_data(seeded):
    c, _ = seeded
    empty = c.get("/api/analytics/overview").json()
    assert empty["total_leads"] == 0 and empty["conversion_rate"] is None
    post_webhook(c, wa_payload())
    lid = c.get("/api/leads").json()[0]["id"]
    c.patch(f"/api/leads/{lid}", json={"status": "converted"})
    d = c.get("/api/analytics/overview").json()
    assert (d["total_leads"], d["converted_leads"], d["conversion_rate"], d["pending_approvals"]) == (1, 1, 100.0, 1)
    assert d["properties_listed"] == 7 and d["properties_matched"] >= 1


def test_times_come_back_as_utc(seeded):
    c, ids = seeded
    lid = c.post("/api/leads", json={"name": "T"}).json()["id"]
    assert c.get(f"/api/leads/{lid}").json()["created_at"].endswith("Z") or "+00:00" in c.get(f"/api/leads/{lid}").json()["created_at"]
    # 11:00 India time must be stored and returned as 05:30 UTC, not as 11:00 with the zone dropped
    from datetime import datetime, timezone
    c.post("/api/site-visits", json={"lead_id": lid, "property_id": ids[0], "scheduled_at": "2030-01-11T11:00:00+05:30"})
    stored = c.get("/api/site-visits").json()[0]["scheduled_at"]  # read back from the database
    assert datetime.fromisoformat(stored.replace("Z", "+00:00")) == datetime(2030, 1, 11, 5, 30, tzinfo=timezone.utc)


def test_claim_lets_only_one_approver_win(seeded):
    c, _ = seeded
    r = c.post("/api/whatsapp/simulate", json={"phone": "919855555555", "text": "2 bhk in Whitefield under 95 lakhs"}).json()
    from app.core.database import SessionLocal
    from app.services.pipeline import claim
    db1, db2 = SessionLocal(), SessionLocal()
    assert claim(db1, r["approval_id"], "pending") is True
    assert claim(db2, r["approval_id"], "pending") is False  # the second broker loses and nothing is sent twice
    db1.close(), db2.close()
    assert c.post(f"/api/approvals/{r['approval_id']}/approve").status_code == 409


def test_live_whatsapp_without_secret_rejects_unsigned_webhooks(client, monkeypatch):
    from app.core.config import get_settings
    s = get_settings()
    monkeypatch.setattr(s, "whatsapp_app_secret", "")
    monkeypatch.setattr(s, "whatsapp_access_token", "token")
    monkeypatch.setattr(s, "whatsapp_phone_number_id", "123")
    body = json.dumps(wa_payload()).encode()
    assert client.post("/api/whatsapp/webhook", content=body, headers={"Content-Type": "application/json"}).status_code == 401
    monkeypatch.setattr(s, "whatsapp_access_token", "")  # simulation: unsigned local testing still works
    assert client.post("/api/whatsapp/webhook", content=body, headers={"Content-Type": "application/json"}).status_code == 200


def as_broker(c) -> dict:
    c.post("/api/users", json={"name": "Bo", "email": "bo@example.com", "password": "password123"})
    tok = c.post("/api/auth/login", json={"email": "bo@example.com", "password": "password123"}).json()["access_token"]
    return {"Authorization": f"Bearer {tok}"}


def test_brokers_cannot_reach_others_ownership_documents(seeded):
    c, _ = seeded
    secret = b"Sale deed. Survey No: 41/2B. Owner: Example Owner."
    doc = c.post("/api/documents/upload", files={"file": ("deed.txt", secret, "text/plain")}, data={"doc_type": "ownership"}).json()
    c.post("/api/documents/upload", files={"file": ("brochure.txt", b"Clubhouse and pool.", "text/plain")}, data={"doc_type": "brochure"})
    b = as_broker(c)
    assert [d["filename"] for d in c.get("/api/documents", headers=b).json()] == ["brochure.txt"]
    q = c.post("/api/documents/query", json={"question": "What is the survey number?"}, headers=b).json()
    assert "41/2B" not in json.dumps(q)
    assert c.get(f"/api/documents/{doc['id']}/file", headers=b).status_code == 404
    assert c.delete(f"/api/documents/{doc['id']}", headers=b).status_code == 404
    assert "41/2B" in json.dumps(c.post("/api/documents/query", json={"question": "What is the survey number?"}).json())  # admin


def test_agent_runs_hidden_for_leads_a_broker_cannot_open(seeded):
    c, _ = seeded
    admin_id = c.get("/api/auth/me").json()["id"]
    lid = c.post("/api/leads", json={"name": "Private", "assigned_to_id": admin_id}).json()["id"]
    c.post("/api/agents/qualify", json={"lead_id": lid, "message": "I am Private, 2 bhk in Whitefield"})
    b = as_broker(c)
    assert all(r["lead_id"] != lid for r in c.get("/api/agents/executions", headers=b).json())
    assert any(r["lead_id"] == lid for r in c.get("/api/agents/executions").json())


def test_matches_follow_changed_requirements(seeded):
    c, _ = seeded
    lid = c.post("/api/leads", json={"location": "Whitefield", "city": "Bengaluru", "bedrooms": 2, "budget_max": 9_500_000,
                                     "intent": "buy", "property_type": "apartment"}).json()["id"]
    c.post("/api/agents/match", json={"lead_id": lid})
    before = {m["title"] for m in c.get(f"/api/leads/{lid}/matches").json()}
    assert "Palm Tower B" in before and len(before) >= 2
    c.post("/api/agents/match", json={"lead_id": lid, "limit": 1})  # a short list must not prune the stored ones
    assert {m["title"] for m in c.get(f"/api/leads/{lid}/matches").json()} == before
    c.patch(f"/api/leads/{lid}", json={"location": "Adyar", "city": "Chennai", "bedrooms": 3, "budget_max": 70_000, "intent": "rent"})
    c.post("/api/agents/match", json={"lead_id": lid})
    assert [m["title"] for m in c.get(f"/api/leads/{lid}/matches").json()] == ["Adyar Rental"]


def test_webhook_keeps_message_when_analysis_fails(seeded, monkeypatch):
    c, _ = seeded
    from app.services import pipeline

    def boom(*a, **k):
        raise RuntimeError("AI provider down")
    monkeypatch.setattr(pipeline, "analyze_inbound", boom)
    assert post_webhook(c, wa_payload("wamid.keep")).json() == {"processed": 1, "duplicates": 0}
    lead = c.get("/api/leads").json()[0]
    assert len(c.get(f"/api/whatsapp/conversations/{lead['id']}/messages").json()) == 1  # saved before the AI ran
    assert c.get("/api/approvals").json() == []


def test_conversation_list_shows_latest_message(seeded):
    c, _ = seeded
    r = c.post("/api/whatsapp/simulate", json={"phone": "919866666666", "text": "2 bhk in Whitefield under 95 lakhs"}).json()
    c.post(f"/api/approvals/{r['approval_id']}/approve", json={"text": "Latest reply"})
    c.post("/api/whatsapp/simulate", json={"phone": "919877777777", "text": "Hello"})
    convs = {x["lead_phone"]: x for x in c.get("/api/whatsapp/conversations").json()}
    assert convs["919866666666"]["last_message"] == "Latest reply"
    assert convs["919877777777"]["last_message"] == "Hello" and convs["919877777777"]["pending_approvals"] == 1


def test_persistence_survives_new_session(seeded):
    c, _ = seeded
    c.post("/api/leads", json={"name": "Persisted"})
    from app.core.database import SessionLocal
    from app.models import Lead
    db = SessionLocal()
    assert db.query(Lead).filter_by(name="Persisted").count() == 1
    db.close()
