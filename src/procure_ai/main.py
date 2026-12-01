from fastapi import FastAPI

from procure_ai.agents.extractor import extract_items
from procure_ai.api import auth, jobs
from procure_ai.deps import CurrentUser
from procure_ai.models.schemas import ExtractionResult

app = FastAPI(title="ProcureAI")
app.include_router(auth.router)
app.include_router(jobs.router)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/extract", response_model=ExtractionResult)
def extract(text: str, _user: CurrentUser):
    # requires login: every call spends Groq credits
    return extract_items(text[:5000])