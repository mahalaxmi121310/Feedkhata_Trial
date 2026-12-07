import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.envelope import fail
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.errors import INTERNAL_ERROR, VALIDATION_ERROR, AppError
from app.db.session import engine

settings = get_settings()
logging.basicConfig(level=settings.log_level)

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Feedkhata cattle-feed shop management API (FIFO batch stock, Spec v1.0).",
    debug=settings.debug,
    docs_url="/docs" if settings.app_env != "production" else None,
    redoc_url="/redoc" if settings.app_env != "production" else None,
    openapi_url="/openapi.json" if settings.app_env != "production" else None,
)

if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
    )

app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError):
    return fail(exc.code, exc.message, status_code=exc.status_code, details=exc.details)


@app.exception_handler(RequestValidationError)
async def validation_handler(_request: Request, exc: RequestValidationError):
    details = []
    for err in exc.errors():
        details.append({"field": ".".join(str(x) for x in err.get("loc", [])), "message": err.get("msg")})
    return fail(VALIDATION_ERROR, "Validation failed", status_code=422, details=details)


@app.exception_handler(Exception)
async def unhandled_handler(_request: Request, exc: Exception):
    logging.exception("Unhandled error: %s", exc)
    return fail(INTERNAL_ERROR, "Internal server error", status_code=500)


@app.get("/health/live", tags=["Health"])
def live():
    return {"status": "alive"}


@app.get("/health/ready", tags=["Health"])
def ready():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"status": "ready"}
