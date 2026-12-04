"""Meta WhatsApp Cloud API: signature verification, webhook parsing, sending with retry.

Without WHATSAPP_ACCESS_TOKEN + WHATSAPP_PHONE_NUMBER_ID the app runs in simulation mode: sends are
recorded with status 'simulated' and never reported as delivered.
"""

import hashlib
import hmac
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings


@dataclass
class Inbound:
    wa_message_id: str
    phone: str
    name: str | None
    msg_type: str
    text: str | None  # None for unsupported types


@dataclass
class StatusUpdate:
    wa_message_id: str
    status: str  # sent | delivered | read | failed
    error: str | None


@dataclass
class SendResult:
    ok: bool
    provider_message_id: str | None
    error: str | None
    simulated: bool


def verify_signature(body: bytes, header: str | None) -> bool:
    s = get_settings()
    secret = s.whatsapp_app_secret
    if not secret:
        # Unsigned requests are allowed only for local simulation; a live WhatsApp setup must verify Meta's signature.
        return not s.whatsapp_live and s.app_env != "production"
    if not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.removeprefix("sha256="))


def parse_webhook(payload: dict) -> tuple[list[Inbound], list[StatusUpdate]]:
    messages, statuses = [], []
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            names = {c.get("wa_id"): c.get("profile", {}).get("name") for c in value.get("contacts", [])}
            for m in value.get("messages", []):
                kind = m.get("type", "unknown")
                text = m.get("text", {}).get("body") if kind == "text" else None
                if kind == "button":
                    text = m.get("button", {}).get("text")
                elif kind == "interactive":
                    inter = m.get("interactive", {})
                    text = (inter.get("button_reply") or inter.get("list_reply") or {}).get("title")
                messages.append(Inbound(m["id"], m["from"], names.get(m["from"]), kind, text))
            for s in value.get("statuses", []):
                err = (s.get("errors") or [{}])[0]
                statuses.append(StatusUpdate(s["id"], s["status"], err.get("title") or err.get("message")))
    return messages, statuses


def send_text(to: str, body: str, attempts: int = 3) -> SendResult:
    s = get_settings()
    if not s.whatsapp_live:
        return SendResult(True, None, None, simulated=True)
    url = f"https://graph.facebook.com/{s.whatsapp_api_version}/{s.whatsapp_phone_number_id}/messages"
    payload = {"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "text", "text": {"body": body, "preview_url": False}}
    last_error = None
    for i in range(attempts):
        try:
            r = httpx.post(url, json=payload, headers={"Authorization": f"Bearer {s.whatsapp_access_token}"}, timeout=15)
            if r.status_code == 200:
                return SendResult(True, r.json()["messages"][0]["id"], None, simulated=False)
            last_error = f"HTTP {r.status_code}: {r.json().get('error', {}).get('message', r.text)[:300]}"
            if r.status_code < 500 and r.status_code != 429:
                break  # 4xx is not retryable (bad number, 24h window closed, bad token)
        except httpx.TransportError as exc:
            last_error = f"network error: {exc}"
        time.sleep(2**i * 0.5)
    return SendResult(False, None, last_error, simulated=False)
