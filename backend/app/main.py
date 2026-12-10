"""The FastAPI application: API under /api/v1, and the built web app on every other path."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text

from app.accounts.router import router as accounts_router
from app.core.db import SessionLocal
from app.core.settings import settings
from app.courses.router import router as courses_router
from app.rehearsal import worker
from app.rehearsal.router import router as rehearsal_router

log = logging.getLogger("rehearse")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CSRF_HEADER = "x-requested-with"


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.worker:
        worker.start()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        lifespan=lifespan,
        title="Rehearse API",
        version="0.1.0",
        docs_url=None if settings.production else "/api/docs",
        redoc_url=None,
        openapi_url=None if settings.production else "/api/openapi.json",
    )

    @app.middleware("http")
    async def csrf_guard(request: Request, call_next):
        """The session is a cookie, so a form on another site could post with it. Browsers
        only let our own page add a custom header (anything else needs CORS, which is off)."""
        if (
            request.method not in SAFE_METHODS
            and request.url.path.startswith("/api/")
            and request.headers.get(CSRF_HEADER) != "rehearse"
        ):
            return JSONResponse({"detail": "Missing X-Requested-With header"}, status_code=403)
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("X-Frame-Options", "DENY")
        if settings.production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    @app.get("/api/health", tags=["health"])
    def health() -> dict:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return {"ok": True}

    app.include_router(accounts_router)
    app.include_router(courses_router)
    app.include_router(rehearsal_router)
    _serve_web_app(app)
    return app


def _serve_web_app(app: FastAPI) -> None:
    """Single-container deployment: the API also serves the built React app."""
    if not settings.static_dir or not Path(settings.static_dir, "index.html").exists():
        return
    static = Path(settings.static_dir).resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def web_app(path: str):
        if path.startswith("api/"):
            raise HTTPException(404, "Not found")
        target = (static / path).resolve()
        if path and target.is_file() and static in target.parents:
            immutable = path.startswith("assets/")
            headers = {"Cache-Control": "public, max-age=31536000, immutable"} if immutable else {}
            return FileResponse(target, headers=headers)
        # Unknown paths are routes of the web app.
        return FileResponse(static / "index.html", headers={"Cache-Control": "no-cache"})


app = create_app()
