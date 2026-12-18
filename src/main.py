from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from src.lifespan import lifespan
from src.monitoring.router import router

app = FastAPI(title="AI 电商经营监管", lifespan=lifespan)
app.include_router(router)


@app.get("/", include_in_schema=False)
def dashboard():
    return FileResponse(Path(__file__).parent / "static" / "index.html")


@app.get("/health")
def health():
    return {"status": "ok"}
