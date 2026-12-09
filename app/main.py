import logging
import os
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.database import get_db
from app.routers import auth, bookings, items, notifications, stats, users_reviews
from app.security import get_jwt_secret_key

logging.basicConfig(
    level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("campus_share")

# Fail fast on start-up (not on the first login) if production has no real JWT secret.
get_jwt_secret_key()

FRONTEND_DIR = Path(__file__).resolve().parents[1] / "frontend"


def get_cors_origins():
    """CORS_ORIGINS: comma-separated list of allowed frontend origins, or '*'."""
    raw = os.environ.get("CORS_ORIGINS", "*")
    origins = [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]
    return origins or ["*"]


app = FastAPI(
    title="CampusShare REST API",
    description=(
        "Peer-to-peer university equipment and textbook sharing platform "
        "with JWT authentication and role/ownership-based authorization. "
        "v4 adds photos, favorites, an availability calendar, booking chat, notifications, "
        "statistics, public lender profiles and login brute-force protection."
    ),
    version="4.0.0",
)


@app.middleware("http")
async def log_requests_and_catch_errors(request: Request, call_next):
    """Log every request and turn unexpected crashes into JSON 500 responses.

    Debugging fix: Starlette's default 500 response is produced *outside* the
    CORS middleware, so the browser reported a misleading "CORS error" instead
    of the real server failure. Catching it here keeps the CORS headers.
    """
    started = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error on %s %s", request.method, request.url.path)
        response = JSONResponse(
            status_code=500,
            content={"detail": "Internal server error. Please try again later."},
        )
    duration_ms = (time.perf_counter() - started) * 1000
    logger.info("%s %s -> %s (%.1f ms)", request.method, request.url.path, response.status_code, duration_ms)
    return response


# Added after the logging middleware, so CORS wraps every response (including 500s).
# Tokens travel in the Authorization header, not cookies, so credentials are not needed.
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
    # Lets the browser read the pagination total and the rate-limit wait time.
    expose_headers=["X-Total-Count", "Retry-After"],
    max_age=600,
)

app.include_router(auth.router)
app.include_router(items.router)
app.include_router(bookings.router)
app.include_router(users_reviews.router)
app.include_router(items.favorites_router)
app.include_router(notifications.router)
app.include_router(stats.router)


@app.get("/", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "service": "CampusShare API",
        "docs_url": "/docs",
        "frontend_url": "/app/",
    }


@app.get("/health", tags=["Health"])
def health_with_database(session: Session = Depends(get_db)):
    """Used by the hosting platform: also verifies the PostgreSQL connection."""
    try:
        session.execute(text("SELECT 1"))
        database = "ok"
    except Exception:
        logger.exception("Database health check failed")
        return JSONResponse(status_code=503, content={"status": "error", "database": "unavailable"})
    return {"status": "ok", "database": database}


# The same frontend can be deployed as a separate static site (see render.yaml)
# or served by the API itself at /app/ (single-service deployment).
if FRONTEND_DIR.is_dir():
    app.mount("/app", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
