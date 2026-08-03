from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router
from app.core.config import get_settings

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.4.0",
    description="Vision-LLM invoice extraction and ERP review platform.",
)
app.include_router(router, prefix=settings.api_v1_prefix)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/", include_in_schema=False)
async def review_ui_placeholder() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")
