from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from procure_ai.agents.extractor import extract_items
from procure_ai.db import Base, SessionLocal, engine
from procure_ai.models.db_models import Job
from procure_ai.models.schemas import ExtractionResult
from procure_ai.services.jobs import run_job


@asynccontextmanager
async def lifespan(app: FastAPI):
    # temporary: create tables on startup; replaced by Alembic migrations with auth
    Base.metadata.create_all(engine)
    yield


app = FastAPI(title="ProcureAI", lifespan=lifespan)


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


class ResearchRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    city: str = Field(min_length=2, max_length=60)


class JobCreated(BaseModel):
    job_id: str
    status: str


class JobOut(BaseModel):
    job_id: str
    status: str
    error: str | None = None
    result: dict | None = None


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/extract", response_model=ExtractionResult)
def extract(req: ExtractRequest):
    return extract_items(req.text)


@app.post("/jobs", response_model=JobCreated, status_code=202)
def create_job(req: ResearchRequest, background: BackgroundTasks):
    with SessionLocal() as db:
        job = Job(input_text=req.text, city=req.city.strip())
        db.add(job)
        db.commit()
        job_id, status = job.id, job.status
    background.add_task(run_job, job_id)
    return JobCreated(job_id=job_id, status=status)


@app.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str):
    with SessionLocal() as db:
        job = db.get(Job, job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return JobOut(job_id=job.id, status=job.status, error=job.error, result=job.result)