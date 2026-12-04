"""Google Calendar for site visits, via OAuth refresh token. Without credentials, visits live only
in the local site_visits table (provider 'local'), which is the calendar the app shows."""

from datetime import datetime, timedelta

import httpx

from app.core.config import get_settings


def create_event(summary: str, start: datetime, description: str, minutes: int = 60) -> tuple[str, str | None, str | None]:
    """Returns (provider, event_id, error)."""
    s = get_settings()
    if not s.calendar_live:
        return "local", None, None
    try:
        tok = httpx.post("https://oauth2.googleapis.com/token", data={
            "client_id": s.google_client_id, "client_secret": s.google_client_secret,
            "refresh_token": s.google_refresh_token, "grant_type": "refresh_token"}, timeout=15)
        tok.raise_for_status()
        r = httpx.post(f"https://www.googleapis.com/calendar/v3/calendars/{s.google_calendar_id}/events",
                       headers={"Authorization": f"Bearer {tok.json()['access_token']}"},
                       json={"summary": summary, "description": description,
                             "start": {"dateTime": start.isoformat()},
                             "end": {"dateTime": (start + timedelta(minutes=minutes)).isoformat()}}, timeout=15)
        r.raise_for_status()
        return "google", r.json()["id"], None
    except httpx.HTTPError as exc:
        # Keep the visit locally; the error is shown on the visit so the broker can add it by hand.
        return "local", None, f"Google Calendar failed: {exc}"
