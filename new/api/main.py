# Interactive Decoupled Pipeline - Backend API
import os
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from .settings import settings
from .routers import pipeline as pipeline_router
from .routers import manga as manga_router

app = FastAPI(
    title="Decoupled Pipeline API",
    description="Interactive image generation pipeline + Light Novel to Manga conversion system.",
    version="3.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_urls,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(pipeline_router.router, prefix="/v1/pipeline", tags=["pipeline"])
app.include_router(manga_router.router, prefix="/v1/manga", tags=["manga"])

# Serve composed page images
_outputs_dir = Path(__file__).resolve().parent / "outputs"
_outputs_dir.mkdir(parents=True, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=str(_outputs_dir)), name="outputs")


@app.get("/")
def root():
    return {"service": "Decoupled Pipeline API", "version": "2.0.0"}


@app.get("/health")
def health():
    runpod_configured = bool(
        settings.runpod_api_key and (
            settings.runpod_endpoint_id
            or settings.qwen_endpoint_id
            or settings.zimage_turbo_endpoint_id
            or settings.zimage_endpoint_id
        )
    )
    return {
        "status": "ok",
        "runpod_mock_mode": settings.runpod_mock_mode,
        "runpod_configured": runpod_configured,
    }
