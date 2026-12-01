from fastapi import FastAPI
from pydantic import BaseModel, Field

from procure_ai.agents.extractor import extract_items
from procure_ai.models.schemas import ExtractionResult, ResearchReport
from procure_ai.services.research import run_research

app = FastAPI(title="ProcureAI")


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class ResearchRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    city: str = Field(min_length=2, max_length=60)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/extract", response_model=ExtractionResult)
def extract(req: ExtractRequest):
    return extract_items(req.text)


@app.post("/research", response_model=ResearchReport)
def research(req: ResearchRequest):
    # temporary synchronous version; becomes a background job in Phase 2
    return run_research(req.text, req.city)