# Integrations

## Meta WhatsApp Cloud API

What you need from the customer's Meta Business account (developers.facebook.com, the WhatsApp product):

| `.env` | Where it comes from |
|---|---|
| `WHATSAPP_ACCESS_TOKEN` | A **System User** permanent token with `whatsapp_business_messaging` (the 24-hour test token expires) |
| `WHATSAPP_PHONE_NUMBER_ID` | WhatsApp, API Setup, Phone number ID (not the phone number itself) |
| `WHATSAPP_APP_SECRET` | App settings, Basic, App secret (used to verify webhook signatures) |
| `WHATSAPP_VERIFY_TOKEN` | Any random string you choose; enter the same one in Meta's webhook settings |

Steps:

1. Deploy behind HTTPS and set the four values. Restart the API. `GET /api/health` should show `"whatsapp": "live"`.
2. In Meta, under WhatsApp, Configuration, Webhook: set the callback URL to `https://<your-host>/api/whatsapp/webhook` and the verify token. Meta calls the GET endpoint, which echoes the challenge.
3. Subscribe to the **messages** field (this carries both incoming messages and delivery statuses).
4. Send a WhatsApp message to the business number. It should appear in Conversations and Approvals.

Data mapping:

| Meta payload | PropWise |
|---|---|
| `messages[].from` | `leads.phone` (lead found or created) |
| `contacts[].profile.name` | `leads.name` if the customer did not state one |
| `messages[].id` | `messages.provider_message_id` and the de-duplication key |
| `text.body`, button and interactive titles | message body, fed to the pipeline |
| image, audio, document, location and other types | stored as unsupported; the broker gets a draft asking the customer to type |
| `statuses[].status` | `messages.status`, which only moves forward: sent, delivered, read, failed |

Sending: approved text goes to `POST /{version}/{phone_number_id}/messages`. 429 and 5xx responses are retried up to 3 times with backoff; 4xx is not retried and is shown on the approval as *failed*, with Meta's message, and can be retried from `POST /api/whatsapp/send`. A sent message is `accepted` until Meta's status webhook says otherwise.

**The 24-hour rule:** free-form text can only be sent within 24 hours of the customer's last message. Later follow-ups need an approved **message template**, which this version does not send yet (see limitations). Meta returns an error in that case and the approval is marked failed.

Without Meta access, `scripts/send_test_webhook.py` posts a correctly signed Meta-shaped webhook to a running API.

## AI provider

`LLM_PROVIDER=auto` uses Anthropic if `ANTHROPIC_API_KEY` is set, otherwise Gemini if `GEMINI_API_KEY` is set, otherwise rules. Calls go over plain HTTPS with 3 retries on 429, 5xx and network errors. Any provider failure falls back to rules for that request and is recorded as `status = fallback` on the agent run, so the pipeline never stops because of the AI provider. Token counts are stored per run when the provider reports them.

## Google Calendar (optional)

Set `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REFRESH_TOKEN` (an OAuth refresh token with the `calendar.events` scope) and optionally `GOOGLE_CALENDAR_ID`. Booking a site visit then also creates a Google Calendar event. If Google fails, the visit is still saved locally and the error is written on the visit's notes. Without credentials every visit uses the local calendar.
