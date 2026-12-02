import httpx

from procure_ai.config import settings

r = httpx.post(
    "https://google.serper.dev/search",
    headers={"X-API-KEY": settings.serper_api_key},
    json={"q": "buy potato 10 kg price", "gl": "in"},
    timeout=20,
)
r.raise_for_status()
for item in r.json().get("organic", [])[:5]:
    print(item["title"], "->", item["link"])