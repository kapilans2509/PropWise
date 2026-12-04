"""Sends a correctly signed, Meta-shaped webhook to a running PropWise API. Integration check for the webhook
path without a Meta account. Usage (from backend/, with the venv active):

    python ../scripts/send_test_webhook.py "Need a 2BHK in Whitefield under 95 lakhs" --phone 919800000099

Uses WHATSAPP_APP_SECRET from .env to sign, exactly as Meta does (X-Hub-Signature-256).
"""

import argparse
import hashlib
import hmac
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.config import get_settings  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("text")
p.add_argument("--phone", default="919800000099")
p.add_argument("--name", default=None)
p.add_argument("--url", default="http://localhost:8000/api/whatsapp/webhook")
a = p.parse_args()

msg_id = f"wamid.test.{int(time.time() * 1000)}"
payload = {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
    "contacts": [{"wa_id": a.phone, "profile": {"name": a.name}}],
    "messages": [{"id": msg_id, "from": a.phone, "type": "text", "text": {"body": a.text}}]}}]}]}
body = json.dumps(payload).encode()
secret = get_settings().whatsapp_app_secret
headers = {"Content-Type": "application/json"}
if secret:
    headers["X-Hub-Signature-256"] = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
r = httpx.post(a.url, content=body, headers=headers)
print(r.status_code, r.text)
