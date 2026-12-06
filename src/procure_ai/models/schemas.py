from pydantic import BaseModel, Field

CATEGORIES = ("packed", "loose", "industrial", "other")


class LineItem(BaseModel):
    name: str
    quantity: float | None = None
    unit: str | None = None
    variety_or_spec: str | None = None
    brand: str | None = None
    target_price: float | None = None
    notes: str | None = None
    category: str = "other"  # packed | loose | industrial | other
    missing_info: list[str] = Field(default_factory=list)
    # filled by code, not by the LLM
    base_quantity: float | None = None
    base_unit: str | None = None


class ExtractionResult(BaseModel):
    items: list[LineItem]
    assumptions: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)


class SupplierDetails(BaseModel):
    availability: str | None = None
    min_order: str | None = None
    delivery_terms: str | None = None
    specs: str | None = None
    phone: str | None = None
    email: str | None = None
    address: str | None = None


class SupplierCandidate(BaseModel):
    item_name: str
    title: str
    link: str
    domain: str
    snippet: str | None = None
    price_text: str | None = None  # raw, like "₹1,250"
    source: str | None = None
    rating: float | None = None
    rating_count: int | None = None
    origin: str  # "shopping" or "organic"
    kind: str = "seller"  # seller | directory | price_info
    price_per_base: float | None = None
    price_base_unit: str | None = None
    details: SupplierDetails | None = None
    # read from the title and snippet only
    company: str | None = None
    company_city: str | None = None
    role: str | None = None  # manufacturer | wholesaler | trader | retailer | unknown


class RankedSupplier(BaseModel):
    domain: str
    title: str
    link: str
    price_type: str
    price_status: str  # ok | outlier | no price | ...
    confidence: str = "quote"  # firm | indicative | quote
    company: str | None = None
    company_city: str | None = None
    role: str | None = None
    price_per_base: float | None = None
    base_unit: str | None = None
    est_total: float | None = None
    rating: float | None = None
    rating_count: int | None = None
    score: float = 0
    reasons: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    details: SupplierDetails | None = None


class ItemReport(BaseModel):
    item: LineItem
    city: str
    typical_price: float | None = None
    typical_by_type: dict[str, float] = Field(default_factory=dict)
    benchmark_range: tuple[float, float] | None = None
    best_pick_link: str | None = None
    suppliers: list[RankedSupplier] = Field(default_factory=list)


class ResearchReport(BaseModel):
    city: str
    generated_at: str
    assumptions: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    items: list[ItemReport] = Field(default_factory=list)
    disclaimer: str = (
        "Prices come from public listings and are indicative, not firm quotes. "
        "Confirm price, stock and delivery with the supplier before ordering."
    )