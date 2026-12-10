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
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from app.api import router
from app.clients import DependencyError, InventoryClient
from app.config import Settings
from app.coordinator import OrderCoordinator

LOG = logging.getLogger("uvicorn.error")
REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")


async def reconcile_until_stopped(coordinator: OrderCoordinator, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(coordinator.reconcile)
        except SQLAlchemyError:
            LOG.error("order_reconciliation_database_unavailable")
        try:
            await asyncio.wait_for(stop.wait(), timeout=2)
        except TimeoutError:
            continue


def create_app(settings: Settings) -> FastAPI:
    engine = create_engine(
        settings.database_url, pool_pre_ping=True, hide_parameters=True,
        pool_size=10, max_overflow=5, pool_timeout=3,
        connect_args={"connect_timeout": 3, "options": "-c statement_timeout=5000 -c lock_timeout=2500"},
    )
    sessions = sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        timeout = httpx.Timeout(2.5, connect=1.0)
        verification = ssl.create_default_context(cafile=settings.TLS_CA_FILE)
        with (
            httpx.Client(base_url=str(settings.USER_SERVICE_URL), timeout=timeout, trust_env=False, verify=verification) as users,
            httpx.Client(base_url=str(settings.PRODUCT_SERVICE_URL), timeout=timeout, trust_env=False, verify=verification) as products,
        ):
            app.state.user_client = users
            app.state.identity_credential = settings.IDENTITY_ORDER_TOKEN.get_secret_value()
            app.state.sessions = sessions
            app.state.coordinator = OrderCoordinator(sessions, InventoryClient(products, settings))
            stop = asyncio.Event()
            worker = asyncio.create_task(reconcile_until_stopped(app.state.coordinator, stop))
            try:
                yield
            finally:
                stop.set()
                await worker
                engine.dispose()

    docs = settings.APP_ENV == "development" and settings.ENABLE_DOCS
    app = FastAPI(
        title="Order Service", lifespan=lifespan, redirect_slashes=False,
        docs_url="/docs" if docs else None, redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        incoming = request.headers.get("x-request-id", "")
        request.state.request_id = incoming if REQUEST_ID.fullmatch(incoming) else uuid4().hex
        try:
            response = await call_next(request)
        except Exception:
            LOG.error("order_request_failed request_id=%s", request.state.request_id)
            response = JSONResponse({"detail": "Error interno"}, status_code=500)
        response.headers["X-Request-Id"] = request.state.request_id
        if actor := getattr(request.state, "audit_actor", None):
            LOG.info(
                "order_request at=%s request_id=%s actor=%s method=%s operation=%s status=%s",
                datetime.now(timezone.utc).isoformat(), request.state.request_id, actor, request.method,
                getattr(request.scope.get("route"), "path", "unknown"), response.status_code,
            )
        return response

    @app.exception_handler(DependencyError)
    async def dependency_error(_, error: DependencyError):
        headers = {"WWW-Authenticate": "Bearer"} if error.status == 401 else None
        return JSONResponse({"detail": str(error)}, status_code=error.status, headers=headers)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(request: Request, _):
        LOG.error("order_database_unavailable request_id=%s", request.state.request_id)
        return JSONResponse({"detail": "Persistencia no disponible"}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_, error: RequestValidationError):
        details = [{"loc": issue["loc"], "type": issue["type"]} for issue in error.errors()]
        return JSONResponse({"detail": details}, status_code=422)

    @app.get("/health")
    def health():
        with sessions() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok", "service": "order-service"}

    app.include_router(router)
    return app


def application() -> FastAPI:
    return create_app(Settings())
