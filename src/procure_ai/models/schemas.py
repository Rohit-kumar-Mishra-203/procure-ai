from pydantic import BaseModel, Field


class LineItem(BaseModel):
    name: str
    quantity: float | None = None
    unit: str | None = None
    variety_or_spec: str | None = None
    brand: str | None = None
    target_price: float | None = None
    notes: str | None = None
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
    price_text: str | None = None   # raw, like "₹1,250"
    source: str | None = None       # seller name from Shopping results
    rating: float | None = None
    details: SupplierDetails | None = None
    price_per_base: float | None = None   # price per kg / per l / per pc
    price_base_unit: str | None = None
    kind: str = "seller"   # seller | directory | price_info
    rating_count: int | None = None
    origin: str                     # "shopping" or "organic"    