import re
from procure_ai.models.schemas import SupplierCandidate

BLOCKED = {
    "youtube.com", "facebook.com", "instagram.com", "pinterest.com",
    "quora.com", "reddit.com", "wikipedia.org", "linkedin.com",
}
DIRECTORIES = {
    "indiamart.com", "m.indiamart.com", "tradeindia.com", "exportersindia.com",
    "justdial.com", "dial4trade.com", "dir.tridge.com", "alibaba.com",
}
PRICE_INFO = {"oneindia.com", "kisandeals.com", "commodityonline.com"}

OTHER_CITIES = [
    "mumbai", "delhi", "bengaluru", "bangalore", "ahmedabad", "kolkata",
    "chennai", "hyderabad", "pune", "lucknow", "surat", "indore",
]
BAD_WORDS = ["seed", "sweet", "powder", "chips", "wafer", "flour"]

BLOCKED |= {"ubuy.co.in"}
DIRECTORIES |= {"merajaipur.com"}
LB_RE = re.compile(r"\b\d+\s?lbs?\b", re.I)


def _in(domain: str, group: set[str]) -> bool:
    return any(domain == g or domain.endswith("." + g) for g in group)






def classify(c: SupplierCandidate) -> str:
    if _in(c.domain, BLOCKED):
        return "blocked"
    if _in(c.domain, DIRECTORIES):
        return "directory"
    if _in(c.domain, PRICE_INFO):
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
    # drop results for other cities (only if the title names one)
    mentioned = [x for x in OTHER_CITIES if x in title]
    if mentioned and city.lower() not in title:
        return False
    if LB_RE.search(title):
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