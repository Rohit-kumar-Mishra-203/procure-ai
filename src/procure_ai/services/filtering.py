import re
from urllib.parse import urlparse

from procure_ai.models.schemas import SupplierCandidate

BLOCKED = {
    "youtube.com", "facebook.com", "instagram.com", "pinterest.com",
    "quora.com", "reddit.com", "wikipedia.org", "linkedin.com",
    "ubuy.co.in", "scribd.com", "desertcart.com",
}
# listings from other countries are useless for an Indian buyer
BLOCKED_SUFFIXES = (
    ".com.sa", ".ae", ".co.uk", ".com.au", ".ca", ".de", ".com.sg", ".sg", ".com.pk",
)
DIRECTORIES = {
    "indiamart.com", "tradeindia.com", "exportersindia.com", "justdial.com",
    "dial4trade.com", "tridge.com", "alibaba.com", "merajaipur.com",
}
PRICE_INFO = {
    "oneindia.com", "kisandeals.com", "commodityonline.com",
    "maikisaan.com", "indianpotato.com", "acrop.app",
    "ceicdata.com", "krashimitra.in", "napanta.com",
}
PRICE_INFO_WORDS = (
    "rate today", "bhav", "price today", "rate/price", "apmc", "mandi rate",
    "price trend", "mandi price", "mandi on", "market price",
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
# accessories and variants that are not the product itself
ACCESSORY_WORDS = (
    "cover", "case", "protector", "tempered", "strap", "skin", "sticker",
    "holder", "spare", "replacement", "refurbished", "renewed", "used",
)
SMART_WORDS = ("smart", "wifi", "wiz")
LB_RE = re.compile(r"\b\d+\s?lbs?\b", re.IGNORECASE)

WHOLESALE_HINTS = ("hyperpure", "lotswholesale", "udaan", "ninjacart")
RETAIL_APPS = (
    "bigbasket", "blinkit", "zepto", "jiomart", "amazon", "flipkart",
    "dmart", "swiggy", "countrydelight", "starquik", "farmlokal",
    "hariyalibasket", "croma", "reliancedigital", "vijaysales", "tatacliq",
    "myntra", "meesho",
)

# a token like "128gb" is a unit value, not a model number like "m35"
UNIT_TOKEN = re.compile(
    r"^\d+(?:\.\d+)?(gb|tb|mb|w|v|kg|g|l|ml|mm|cm|inch|pcs|mah|hz|kw|hp|a)$"
)
DIM_TOKEN = re.compile(r"^(\d+(?:\.\d+)?)(mm|cm|inch|w)$")


def _in(domain: str, group: set[str]) -> bool:
    """Match exact domain or any subdomain (m.indiamart.com, dir.indiamart.com)."""
    return any(domain == g or domain.endswith("." + g) for g in group)


def _foreign(domain: str) -> bool:
    return any(domain.endswith(s) for s in BLOCKED_SUFFIXES)


def classify(c: SupplierCandidate) -> str:
    if _in(c.domain, BLOCKED) or _foreign(c.domain):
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


def _norm(s: str) -> str:
    """Glue numbers to their units: '9-Watt' -> '9w', '10 mm' -> '10mm'."""
    s = s.lower()
    s = re.sub(r"(\d)\s*-?\s*watts?\b", r"\1w", s)
    s = re.sub(r"(\d)\s+(gb|tb|mb|w|v|kg|g|l|ml|mm|cm|inch|mah|hz)\b", r"\1\2", s)
    return s


def _tokens(s: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", s.lower()) if len(t) > 1]


def _has(toks: set[str], t: str) -> bool:
    """Word present, allowing a simple plural (onion/onions)."""
    return (
        t in toks
        or t + "s" in toks
        or t + "es" in toks
        or (t.endswith("s") and t[:-1] in toks)
    )


def _spec_ok(spec: str | None, text_toks: set[str]) -> bool:
    """Model numbers (m35) and sizes (10mm, 2inch, 9w) in the spec must appear in the listing."""
    if not spec:
        return True
    for t in _tokens(_norm(spec)):
        m = DIM_TOKEN.match(t)
        if m:
            num, unit = m.groups()
            if t in text_toks:
                continue
            if unit == "mm" and f"m{num}" in text_toks:  # "M10 bolt" means 10mm
                continue
            return False
        if (
            re.search(r"[a-z]", t)
            and re.search(r"\d", t)
            and not UNIT_TOKEN.match(t)
            and t not in text_toks
        ):
            return False
    return True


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
    wanted_toks = set(_tokens(f"{item_name} {spec or ''} {brand or ''}"))
    name_toks = _tokens(item_name)
    brand_toks = _tokens(brand or "")
    title_toks = set(_tokens(_norm(title)))
    text_toks = set(_tokens(_norm(text)))

    # directory pages often keep the brand and details in the snippet, so look in both
    if brand_toks and not all(_has(text_toks, t) for t in brand_toks):
        return False

    if category == "packed":
        if not brand_toks and name_toks and not any(_has(text_toks, t) for t in name_toks):
            return False
        if any(w in title_toks and w not in wanted_toks for w in ACCESSORY_WORDS):
            return False
        if not ({"phone", "mobile"} & set(name_toks)) and any(
            w in title_toks and w not in wanted_toks for w in SMART_WORDS
        ):
            return False
    elif category == "industrial":
        # "pvc pipe" -> the head word "pipe" must be present; size is checked below
        if name_toks and not _has(text_toks, name_toks[-1]):
            return False
    else:
        if name_toks and not all(_has(text_toks, t) for t in name_toks):
            return False
        if any(w in title_toks and w not in wanted_toks for w in BAD_WORDS):
            return False

    if category in ("packed", "industrial") and not _spec_ok(spec, text_toks):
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