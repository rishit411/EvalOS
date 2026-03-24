import logging
from time import perf_counter
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
from fastapi import Request
from fastapi.responses import FileResponse, Response

from api.routes import router
from config import get_settings

settings = get_settings()
BASE_DIR = Path(__file__).resolve().parent
logger = logging.getLogger("evalos")

app = FastAPI(title=settings.app_name, version=settings.app_version, debug=settings.debug)
app.include_router(router)


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    start = perf_counter()
    request_id = request.headers.get("x-request-id", str(uuid4()))
    response = await call_next(request)
    elapsed_ms = round((perf_counter() - start) * 1000, 2)
    response.headers["x-request-id"] = request_id
    response.headers["x-latency-ms"] = str(elapsed_ms)
    logger.info("%s %s -> %s (%sms)", request.method, request.url.path, response.status_code, elapsed_ms)
    return response


@app.get("/")
def root() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "status": "running",
    }


@app.get("/app")
def web_app() -> FileResponse:
    response = FileResponse(BASE_DIR / "web" / "index.html")
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


@app.get("/favicon.ico")
def favicon() -> Response:
    return Response(status_code=204)
