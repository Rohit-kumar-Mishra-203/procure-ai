import json

import httpx

from procure_ai.config import settings

print("token set     :", bool(settings.apify_token))
print("actor id      :", settings.apify_actor_id or "(empty)")
print("template      :", settings.apify_input_template or "(empty)")

if not settings.apify_enabled:
    raise SystemExit("\nOne of APIFY_TOKEN / APIFY_ACTOR_ID / APIFY_INPUT_TEMPLATE is empty in .env")

try:
    body = json.loads(
        settings.apify_input_template.replace("{query}", "Crompton ceiling fan").replace(
            "{city}", "Bhilwara"
        )
    )
except ValueError as e:
    raise SystemExit(f"\nAPIFY_INPUT_TEMPLATE is not valid JSON: {e}") from None

url = f"https://api.apify.com/v2/acts/{settings.apify_actor_id}/run-sync-get-dataset-items"
r = httpx.post(
    url,
    params={"limit": 3, "timeout": 120},
    headers={"Authorization": f"Bearer {settings.apify_token}"},
    json=body,
    timeout=150,
)
print("\nstatus        :", r.status_code)
print("response      :", r.text[:600])