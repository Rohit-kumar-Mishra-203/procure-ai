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
    
    
    
class SupplierCandidate(BaseModel):
    item_name: str
    title: str
    link: str
    domain: str
    snippet: str | None = None
    price_text: str | None = None   # raw, like "₹1,250"
    source: str | None = None       # seller name from Shopping results
    rating: float | None = None
    rating_count: int | None = None
    origin: str                     # "shopping" or "organic"    