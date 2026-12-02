import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from procure_ai import rate_limit
from procure_ai.agents.extractor import extract_items
from procure_ai.api import auth, jobs, usage, feedback
from procure_ai.config import settings
from procure_ai.deps import CurrentUser
from procure_ai.models.schemas import ExtractionResult

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s"
)
log = logging.getLogger("procure.access")

app = FastAPI(
    title="ProcureAI",
    # the interactive docs are for development only
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,  # we use bearer tokens, not cookies
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def observe(request: Request, call_next):
    """Request ID, access log (path only, never query strings or headers), security headers."""
    rid = uuid.uuid4().hex[:12]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:  # noqa: BLE001
        log.exception("rid=%s unhandled error on %s %s", rid, request.method, request.url.path)
        response = JSONResponse(
            {"detail": "Internal server error", "request_id": rid}, status_code=500
        )

    ms = (time.perf_counter() - start) * 1000
    ip = request.client.host if request.client else "-"
    log.info(
        "rid=%s %s %s -> %s %.0fms ip=%s",
        rid, request.method, request.url.path, response.status_code, ms, ip,
    )

    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        response.headers["Cache-Control"] = "no-store"
    return response


app.include_router(auth.router)
app.include_router(jobs.router)
app.include_router(usage.router)
app.include_router(feedback.router)


class ExtractRequest(BaseModel):
    text: str = Field(min_length=1, max_length=5000)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/extract", response_model=ExtractionResult)
def extract(req: ExtractRequest, user: CurrentUser):
    # every call spends Groq credits, so cap it per user
    if not rate_limit.allow(f"extract:{user.id}", 30, 3600):
        return JSONResponse({"detail": "Too many requests. Try again later."}, status_code=429)
    return extract_items(req.text)