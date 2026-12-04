# Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "Cannot reach the PropWise server" in the UI | The API isn't running on port 8000. Start it (README). In Docker, check `docker compose logs backend`. |
| Meta says the webhook could not be verified | `WHATSAPP_VERIFY_TOKEN` in `.env` differs from what was entered in Meta, or the API wasn't restarted after setting it. The endpoint returns 403 on mismatch. |
| Webhook calls return 401 "Invalid signature" | `WHATSAPP_APP_SECRET` is wrong (it is the *app* secret, not the access token), or a proxy is rewriting the request body. |
| Messages arrive but nothing appears | Check the app is subscribed to the **messages** field. Look for `"msg": "webhook"` log lines: `duplicates` > 0 means Meta re-delivered something already processed. |
| Approval shows *failed* with "HTTP 400 ... re-engagement" or similar | The 24-hour window is closed; a template message is needed. See INTEGRATIONS.md. |
| Approval shows *failed* with HTTP 401 | The access token expired (test tokens last 24 hours). Use a System User token. |
| Every reply says *Simulated, not sent* | WhatsApp credentials are not set; `GET /api/health` shows `"whatsapp": "simulation"`. |
| Drafts look template-like | No AI key, so rules mode. With a key, check **Analytics, Agent runs** for `fallback` rows; the `error` column says why (for example an unsupported claim was caught). |
| A lead is "not suitable" unexpectedly | Open the lead: the reasons are listed. Common causes are a city outside *Cities served* in Settings, or a budget under half the cheapest comparable listing. |
| No matches for a lead | Matching needs a location (locality or city) and a budget or bedroom count; it hides anything more than 20% over budget and anything not *available*. |
| Upload rejected with 415 | Only PDF, TXT, MD, PNG and JPG are allowed, and the content must match the extension. |
| A PDF uploads but questions find nothing | It is a scanned image PDF with no text layer; OCR is not enabled. The library entry says so. |
| 429 "Rate limit exceeded" | More than `RATE_LIMIT_PER_MINUTE` API calls from one IP in a minute. Raise it in `.env` if needed. |
| API refuses to start: "Set JWT_SECRET" | `APP_ENV=production` with the default secret. Set a random `JWT_SECRET`. |

Every API error response carries an `X-Request-ID` header; search the logs for it.
