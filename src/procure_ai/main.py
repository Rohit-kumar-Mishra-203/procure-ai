from fastapi import FastAPI

app = FastAPI(title="ProcureAI")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def root():
    return {"name": "ProcureAI", "docs": "/docs", "health": "/health"}