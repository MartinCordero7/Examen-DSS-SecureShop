import asyncio
import logging
import re
import ssl
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from uuid import uuid4

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.internal import router as internal_router
from app.api.v1.api import api_router
from app.core.config import settings
from app.crud.reservation import expire_reservations
from app.db.seed import seed_database
from app.db.session import SessionLocal, engine

LOG = logging.getLogger("uvicorn.error")
REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


async def expire_until_stopped(stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(expire_reservations, SessionLocal)
        except SQLAlchemyError:
            LOG.error("inventory_expiration_database_unavailable")
        try:
            await asyncio.wait_for(stop.wait(), timeout=5)
        except TimeoutError:
            continue


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.IDENTITY_PRODUCT_TOKEN is None:
        raise RuntimeError("Falta la credencial técnica de identidad de Products")
    if settings.APP_ENV == "development" and settings.ENABLE_SEED:
        await asyncio.to_thread(seed_database)

    timeout = httpx.Timeout(settings.USER_SERVICE_TIMEOUT_SECONDS, connect=2.0)
    async with httpx.AsyncClient(
        base_url=str(settings.USER_SERVICE_URL), timeout=timeout, follow_redirects=False, trust_env=False,
        verify=ssl.create_default_context(cafile=settings.TLS_CA_FILE),
    ) as client:
        app.state.user_service_client = client
        stop = asyncio.Event()
        worker = asyncio.create_task(expire_until_stopped(stop))
        try:
            yield
        finally:
            stop.set()
            await worker
            engine.dispose()


docs = settings.APP_ENV == "development" and settings.ENABLE_DOCS
app = FastAPI(
    title=settings.APP_NAME, version=settings.APP_VERSION, lifespan=lifespan,
    docs_url="/docs" if docs else None, redoc_url=None, openapi_url="/openapi.json" if docs else None,
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    incoming = request.headers.get("x-request-id", "")
    request.state.request_id = incoming if REQUEST_ID.fullmatch(incoming) else uuid4().hex
    try:
        response = await call_next(request)
    except Exception:
        LOG.error("product_request_failed request_id=%s", request.state.request_id)
        response = JSONResponse({"detail": "Error interno"}, status_code=500)
    response.headers["X-Request-Id"] = request.state.request_id
    if actor := getattr(request.state, "audit_actor", None):
        LOG.info(
            "product_request at=%s request_id=%s actor=%s scope=%s method=%s operation=%s status=%s",
            datetime.now(timezone.utc).isoformat(), request.state.request_id, actor,
            getattr(request.state, "audit_scope", "user"), request.method,
            getattr(request.scope.get("route"), "path", "unknown"), response.status_code,
        )
    return response


@app.exception_handler(SQLAlchemyError)
async def database_error(request: Request, _):
    LOG.error("product_database_error request_id=%s", request.state.request_id)
    return JSONResponse({"detail": "Persistencia no disponible"}, status_code=503)


@app.exception_handler(RequestValidationError)
async def validation_error(_, error: RequestValidationError):
    details = [{"loc": issue["loc"], "type": issue["type"]} for issue in error.errors()]
    return JSONResponse({"detail": details}, status_code=422)


@app.get("/health", tags=["Health"])
def health():
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
    return {"status": "ok", "service": settings.APP_NAME}


app.include_router(api_router, prefix=settings.API_V1_STR)
app.include_router(internal_router)
