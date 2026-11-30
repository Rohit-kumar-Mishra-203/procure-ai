from urllib.parse import urlparse

import httpx

from procure_ai.config import settings
from procure_ai.models.schemas import LineItem, SupplierCandidate

SERPER_URL = "https://google.serper.dev"
HEADERS = {"X-API-KEY": settings.serper_api_key, "Content-Type": "application/json"}


def build_queries(item: LineItem, city: str) -> list[str]:
    spec = f" {item.variety_or_spec}" if item.variety_or_spec else ""
    qty = f"{item.quantity:g} {item.unit}" if item.quantity and item.unit else ""
    base = f"{item.name}{spec}"
    return [
        f"buy {base} {qty} price {city}".strip(),
        f"{base} wholesale supplier {city}",
        f"{base} bulk price online India",
    ]


def _domain(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _post(client: httpx.Client, endpoint: str, query: str) -> dict:
    r = client.post(
        f"{SERPER_URL}/{endpoint}",
        headers=HEADERS,
        json={"q": query, "gl": "in", "hl": "en", "num": 10},
        timeout=20,
    )
    r.raise_for_status()
    return r.json()


def search_item(item: LineItem, city: str) -> list[SupplierCandidate]:
    candidates: list[SupplierCandidate] = []
    queries = build_queries(item, city)

    with httpx.Client() as client:
        # Shopping results carry structured prices, so use the first query
        try:
            for s in _post(client, "shopping", queries[0]).get("shopping", []):
                link = s.get("link")
                if not link:
                    continue
                candidates.append(
                    SupplierCandidate(
                        item_name=item.name,
                        title=s.get("title", ""),
                        link=link,
                        domain=(s.get("source") or _domain(link)).lower(),
                        price_text=s.get("price"),
                        source=s.get("source"),
                        rating=s.get("rating"),
                        rating_count=s.get("ratingCount"),
                        origin="shopping",
                    )
                )
        except httpx.HTTPError as e:
            print(f"[shopping search failed] {e}")

        # Organic results find wholesalers and B2B sellers
        for q in queries:
            try:
                for o in _post(client, "search", q).get("organic", []):
                    link = o.get("link")
                    if not link:
                        continue
                    candidates.append(
                        SupplierCandidate(
                            item_name=item.name,
                            title=o.get("title", ""),
                            link=link,
                            domain=_domain(link),
                            snippet=o.get("snippet"),
                            origin="organic",
                        )
                    )
            except httpx.HTTPError as e:
                print(f"[organic search failed] {e}")

    return dedupe(candidates)



def dedupe(items: list[SupplierCandidate]) -> list[SupplierCandidate]:
    """Keep one result per link, preferring shopping results (they have prices)."""
    seen: dict[str, SupplierCandidate] = {}
    for c in items:
        existing = seen.get(c.link)
        if existing is None or (c.origin == "shopping" and existing.origin != "shopping"):
            seen[c.link] = c
    return list(seen.values())