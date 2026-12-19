import logging
import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.config import settings
from app.routes import auth, health, ops, scan, shares

LOG_FILE = Path(os.getenv("LOG_FILE", Path(__file__).resolve().parent.parent / "run.log"))


def setup_logging():
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(
        fmt="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
        datefmt="%H:%M:%S",
    )

    stream_handler = logging.StreamHandler(sys.stdout)
    stream_handler.setFormatter(formatter)

    file_handler = logging.FileHandler(LOG_FILE, mode="a", encoding="utf-8")
    file_handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    root_logger.handlers = [stream_handler, file_handler]

    # Propagate uvicorn and app loggers to root so they stream to stdout and file
    for logger_name in ("uvicorn", "uvicorn.error", "uvicorn.access", "app"):
        l = logging.getLogger(logger_name)
        l.propagate = True


setup_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    logging.info("Server started. Logging to console and %s", LOG_FILE)
    yield
    logging.info("Server shutting down.")


def create_app() -> FastAPI:
    app = FastAPI(title="LibCloud", lifespan=lifespan)

    origins = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
    ]
    if settings.frontend_url:
        origins.append(settings.frontend_url)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # SVG responses embed base64 icons and compress extremely well.
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.include_router(auth.router)
    app.include_router(scan.router)
    app.include_router(shares.router)
    app.include_router(health.router)
    app.include_router(ops.router)

    @app.middleware("http")
    async def ops_noindex(request, call_next):
        response = await call_next(request)
        path = request.url.path
        if path == "/ops" or path.startswith(("/ops/", "/api/ops")):
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
            response.headers.setdefault("Cache-Control", "no-store")
            response.headers.setdefault("X-Content-Type-Options", "nosniff")
            response.headers.setdefault(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
            )
        return response

    return app


app = create_app()
