import re
from urllib.parse import urlparse

from procure_ai.models.schemas import SupplierCandidate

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
    "ceicdata.com", "krashimitra.in",
}
PRICE_INFO_WORDS = (
    "rate today", "bhav", "price today", "rate/price", "apmc", "mandi rate",
)
PRICE_INFO_PATHS = ("/bhav", "/mandi", "/rates", "/price-today", "/prices/")

OTHER_CITIES = [
    "mumbai", "delhi", "bengaluru", "bangalore", "ahmedabad", "kolkata",
    "chennai", "hyderabad", "pune", "lucknow", "surat", "indore",
    "gurugram", "gurgaon", "asansol", "bhilai", "bhailai", "dhaulpur",
    "noida", "ghaziabad", "nagpur", "patna", "kanpur", "thane", "vadodara",
    "coimbatore", "kochi", "bhopal", "ludhiana", "chandigarh",
]
BAD_WORDS = ["seed", "sweet", "powder", "chips", "wafer", "flour"]
LB_RE = re.compile(r"\b\d+\s?lbs?\b", re.IGNORECASE)

WHOLESALE_HINTS = ("hyperpure", "lotswholesale", "udaan", "ninjacart")
RETAIL_APPS = (
    "bigbasket", "blinkit", "zepto", "jiomart", "amazon", "flipkart",
    "dmart", "swiggy", "countrydelight", "starquik", "farmlokal",
    "hariyalibasket", "croma", "reliancedigital", "vijaysales", "tatacliq",
    "myntra", "meesho",
)


def _in(domain: str, group: set[str]) -> bool:
    """Match exact domain or any subdomain (m.indiamart.com, dir.indiamart.com)."""
    return any(domain == g or domain.endswith("." + g) for g in group)


def classify(c: SupplierCandidate) -> str:
    if _in(c.domain, BLOCKED):
        return "blocked"
    if _in(c.domain, DIRECTORIES):
        return "directory"
    # known wholesalers are sellers, never news/benchmark pages
    if any(h in c.domain for h in WHOLESALE_HINTS):
        return "seller"
    path = urlparse(c.link).path.lower()
    if (
        _in(c.domain, PRICE_INFO)
        or any(w in c.title.lower() for w in PRICE_INFO_WORDS)
        or any(p in path for p in PRICE_INFO_PATHS)
    ):
        return "price_info"
    return "seller"


def _slug_text(c: SupplierCandidate) -> str:
    return f"{c.title} {urlparse(c.link).path}".lower()


def wrong_city(c: SupplierCandidate, city: str) -> bool:
    """True if the title or URL names a different city and not the user's city."""
    text = _slug_text(c)
    if city.lower() in text:
        return False
    return any(x in text for x in OTHER_CITIES)


def _tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower()) if len(t) > 1]


def is_relevant(
    c: SupplierCandidate,
    item_name: str,
    city: str,
    spec: str | None,
    category: str = "other",
    brand: str | None = None,
) -> bool:
    title = c.title.lower()
    text = f"{title} {(c.snippet or '').lower()}"
    wanted = f"{item_name} {spec or ''} {brand or ''}".lower()
    name_toks = _tokens(item_name)
    brand_toks = _tokens(brand or "")

    if category == "packed":
        # real product titles say "Samsung Galaxy M35", not "mobile phone"
        if brand_toks:
            if not all(t in title for t in brand_toks):
                return False
        elif name_toks and not any(t in text for t in name_toks):
            return False
    else:
        # every word of the item name must appear in the title
        if name_toks and not all(t in title for t in name_toks):
            return False
        # drop obviously different products unless the user asked for them
        if any(w in title and w not in wanted for w in BAD_WORDS):
            return False

    if LB_RE.search(title):  # US-style pound packs
        return False
    return not wrong_city(c, city)


def clean(
    candidates,
    item_name: str,
    city: str,
    spec: str | None = None,
    category: str = "other",
    brand: str | None = None,
):
    out = []
    for c in candidates:
        kind = classify(c)
        if kind == "blocked":
            continue
        if not is_relevant(c, item_name, city, spec, category, brand):
            continue
        c.kind = kind
        out.append(c)
    return out


def price_type(c: SupplierCandidate) -> str:
    """Label so different kinds of prices are never mixed up."""
    if c.kind == "price_info":
        return "benchmark"
    if c.kind == "directory":
        return "directory quote"
    if any(h in c.domain for h in WHOLESALE_HINTS):
        return "wholesale"
    if any(h in c.domain for h in RETAIL_APPS):
        return "retail"
    return "supplier"  # farms, exporters, small direct sellers