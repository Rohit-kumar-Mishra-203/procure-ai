import re

from procure_ai.models.schemas import SupplierCandidate
from urllib.parse import urlparse


BLOCKED = {
    "youtube.com", "facebook.com", "instagram.com", "pinterest.com",
    "quora.com", "reddit.com", "wikipedia.org", "linkedin.com",
    "ubuy.co.in",
}
DIRECTORIES = {
    "indiamart.com", "tradeindia.com", "exportersindia.com", "justdial.com",
    "dial4trade.com", "tridge.com", "alibaba.com", "merajaipur.com",
}
PRICE_INFO = {
    "oneindia.com", "kisandeals.com", "commodityonline.com",
    "maikisaan.com", "indianpotato.com", "acrop.app",
}
PRICE_INFO_WORDS = ("rate today", "bhav", "price today", "rate/price", "apmc", "mandi rate")

OTHER_CITIES = [
    "mumbai", "delhi", "bengaluru", "bangalore", "ahmedabad", "kolkata",
    "chennai", "hyderabad", "pune", "lucknow", "surat", "indore",
]
BAD_WORDS = ["seed", "sweet", "powder", "chips", "wafer", "flour"]
LB_RE = re.compile(r"\b\d+\s?lbs?\b", re.I)

WHOLESALE_HINTS = ("hyperpure", "lotswholesale", "udaan", "ninjacart")



def _slug_text(c: SupplierCandidate) -> str:
    return f"{c.title} {urlparse(c.link).path}".lower()


def wrong_city(c: SupplierCandidate, city: str) -> bool:
    text = _slug_text(c)
    if city.lower() in text:
        return False
    return any(x in text for x in OTHER_CITIES)

def _in(domain: str, group: set[str]) -> bool:
    """Match exact domain or any subdomain (m.indiamart.com, dir.indiamart.com)."""
    return any(domain == g or domain.endswith("." + g) for g in group)


def classify(c: SupplierCandidate) -> str:
    if _in(c.domain, BLOCKED):
        return "blocked"
    if _in(c.domain, DIRECTORIES):
        return "directory"
    if any(h in c.domain for h in WHOLESALE_HINTS):
        return "seller"
    if _in(c.domain, PRICE_INFO) or any(w in c.title.lower() for w in PRICE_INFO_WORDS):
        return "price_info"
    return "seller"


def is_relevant(c: SupplierCandidate, item_name: str, city: str, spec: str | None) -> bool:
    title = c.title.lower()
    wanted = (item_name + " " + (spec or "")).lower()

    if item_name.lower() not in title:
        return False
    # drop obviously different products unless the user asked for them
    if any(w in title and w not in wanted for w in BAD_WORDS):
        return False
    # drop US-style pound packs
    if LB_RE.search(title):
        return False
    # drop results for other cities (only if the title names one)
    mentioned = [x for x in OTHER_CITIES if x in title]
    if mentioned and city.lower() not in title:
        return False
    return True


def clean(candidates, item_name: str, city: str, spec: str | None = None):
    out = []
    for c in candidates:
        kind = classify(c)
        if kind == "blocked":
            continue
        if not is_relevant(c, item_name, city, spec):
            continue
        c.kind = kind
        out.append(c)
    return out


def price_type(c: SupplierCandidate) -> str:
    """Heuristic label so different kinds of prices are never mixed up."""
    if c.kind == "price_info":
        return "benchmark"
    if c.kind == "directory":
        return "directory quote"
    if any(h in c.domain for h in WHOLESALE_HINTS):
        return "wholesale"
    return "retail"