"""FastAPI application entrypoint for ShravnCare (ADR-001, ADR-007, ADR-009)."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.adapters.fake.shared_state import (
    InMemoryJtiDenylist,
    InMemoryOtpStore,
    InMemoryRateLimiter,
)
from app.adapters.redis.adapters import (
    RedisJtiDenylist,
    RedisOtpStore,
    RedisRateLimiter,
    RedisRealtimePubSub,
)
from app.container import build_container
from app.database import create_engine_from_settings, create_session_factory
from app.modules.audit.repo import AuditRepo
from app.modules.audit.service import AuditService
from app.modules.billing.gst import GstInvoiceService
from app.modules.billing.ledger import DoubleEntryLedger
from app.modules.billing.razorpay_client import RazorpayClient
from app.modules.billing.repo import BillingRepo
from app.modules.billing.router import router as billing_router
from app.modules.billing.service import BillingService
from app.modules.billing.webhooks import WebhookProcessor
from app.modules.core.beneficiaries import InstitutionalPricingService
from app.modules.core.documents import DocumentService
from app.modules.core.expansion import ExpansionService
from app.modules.core.org_groups import BranchMetricsSnapshot, OrgGroupService
from app.modules.core.repo import CoreRepo
from app.modules.core.router import (
    growth_router,
    public_growth_router,
    support_router,
)
from app.modules.core.router import router as core_router
from app.modules.core.schemas import TenantKind
from app.modules.core.service import CoreService
from app.modules.identity.jwt import JwtService
from app.modules.identity.otp import OtpService
from app.modules.identity.privacy_router import privacy_router
from app.modules.identity.repo import IdentityRepo
from app.modules.identity.router import require_auth
from app.modules.identity.router import router as identity_router
from app.modules.identity.service import IdentityService
from app.modules.notifications.consumers import NotificationOutboxConsumer
from app.modules.notifications.repo import NotificationsRepo
from app.modules.notifications.service import NotificationsService
from app.modules.reporting.repo import ReportingRepo
from app.modules.reporting.router import router as reporting_router
from app.modules.reporting.service import ReportingService
from app.modules.seva.phase2_repo import SevaPhase2Repo
from app.modules.seva.phase2_router import router as seva_phase2_router
from app.modules.seva.phase2_service import SevaPhase2Service
from app.modules.seva.repo import SevaRepo
from app.modules.seva.router import router as seva_router
from app.modules.seva.service import SevaService
from app.ports.shared_state import JtiDenylistPort, OtpStorePort, RateLimiterPort
from app.routers.realtime import InMemoryRealtimePubSub, RealtimeGateway, RealtimePubSub
from app.routers.realtime import router as realtime_router
from app.settings import Settings, get_settings
from app.worker.jobs.reconciliation import ReconciliationService

_MUTATING_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_IDEMPOTENCY_EXEMPT_PREFIXES = (
    "/v1/auth/",
    "/v1/webhooks/razorpay",
    "/v1/growth/partner-inquiry",
)
_MAX_API_BODY_BYTES = 1_048_576  # 1 MB standard API cap
_MAX_MEDIA_BODY_BYTES = 5_242_880  # 5 MB media/presign cap
_RATE_LIMIT_RULES: tuple[tuple[str, int], ...] = (
    ("/v1/auth/send-otp", 15),
    ("/v1/auth/verify-otp", 20),
    ("/v1/auth/refresh", 30),
    ("/v1/auth/google", 20),
    ("/v1/growth/unserviced-demand", 30),
    ("/v1/growth/partner-inquiry", 10),
    ("/v1/support/tickets", 15),
    ("/v1/seva/home-audits/report/", 30),
)
_RATE_LIMIT_WINDOW_S = 60.0
_RATE_LIMIT_MAX_BUCKETS = 4096
_REQ_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the ShravnCare FastAPI application."""
    cfg = settings or get_settings()

    rate_limiter: RateLimiterPort = (
        RedisRateLimiter(cfg.redis_url)
        if cfg.persistence_mode == "postgres"
        else InMemoryRateLimiter(max_buckets=_RATE_LIMIT_MAX_BUCKETS)
    )
    jti_denylist: JtiDenylistPort = (
        RedisJtiDenylist(cfg.redis_url)
        if cfg.persistence_mode == "postgres"
        else InMemoryJtiDenylist()
    )
    otp_store: OtpStorePort = (
        RedisOtpStore(cfg.redis_url) if cfg.persistence_mode == "postgres" else InMemoryOtpStore()
    )
    realtime_pubsub: RealtimePubSub = (
        RedisRealtimePubSub(cfg.redis_url)
        if cfg.persistence_mode == "postgres"
        else InMemoryRealtimePubSub()
    )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        engine = create_engine_from_settings(cfg)
        application.state.engine = engine
        application.state.session_factory = create_session_factory(engine)
        if cfg.persistence_mode == "postgres":
            async with application.state.session_factory() as session:
                await application.state.core_repo.upsert_tenant(session, tenant=platform_tenant)
                await session.commit()
        try:
            yield
        finally:
            if isinstance(rate_limiter, RedisRateLimiter):
                await rate_limiter.close()
            if isinstance(jti_denylist, RedisJtiDenylist):
                await jti_denylist.close()
            if isinstance(otp_store, RedisOtpStore):
                await otp_store.close()
            if isinstance(realtime_pubsub, RedisRealtimePubSub):
                await realtime_pubsub.close()
            await engine.dispose()

    app = FastAPI(
        title="ShravnCare API",
        version=cfg.app_version,
        openapi_url="/v1/openapi.json" if cfg.app_env != "production" else None,
        docs_url="/v1/docs" if cfg.app_env != "production" else None,
        redoc_url=None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-Id"],
    )

    @app.middleware("http")
    async def security_and_idempotency_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        raw_req_id = request.headers.get("X-Request-ID", "").strip()
        req_id = raw_req_id if _REQ_ID_RE.fullmatch(raw_req_id) else str(uuid4())
        request.state.request_id = req_id
        t0 = time.perf_counter()
        path = request.url.path

        limit = (
            _MAX_MEDIA_BODY_BYTES
            if (
                path.startswith("/v1/core/documents/")
                or path.endswith("/photos")
                or path.endswith("/proof-photos")
            )
            else _MAX_API_BODY_BYTES
        )
        cl_header = request.headers.get("Content-Length")
        if cl_header is not None:
            try:
                content_len = int(cl_header)
            except ValueError:
                content_len = 0
            if content_len > limit:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "PAYLOAD_TOO_LARGE",
                            "message": f"Request payload exceeds {limit} byte limit.",
                        }
                    },
                )
        elif request.method in _MUTATING_METHODS:
            raw_body = await request.body()
            if len(raw_body) > limit:
                return JSONResponse(
                    status_code=413,
                    content={
                        "error": {
                            "code": "PAYLOAD_TOO_LARGE",
                            "message": f"Request payload exceeds {limit} byte limit.",
                        }
                    },
                )

        xff = request.headers.get("X-Forwarded-For", "").strip()
        client_ip = (
            xff.split(",")[-1].strip()
            if xff
            else (request.client.host if request.client else "unknown")
        )
        for prefix, max_per_min in _RATE_LIMIT_RULES:
            if path.startswith(prefix):
                allowed = await rate_limiter.allow(
                    f"{prefix}:{client_ip}", max_per_min, int(_RATE_LIMIT_WINDOW_S)
                )
                if not allowed:
                    return JSONResponse(
                        status_code=429,
                        headers={"Retry-After": "60"},
                        content={
                            "error": {
                                "code": "RATE_LIMIT_EXCEEDED",
                                "message": "Too many requests. Please retry after 60 seconds.",
                            }
                        },
                    )
                break

        if (
            request.method in _MUTATING_METHODS
            and path.startswith("/v1/")
            and not path.startswith(_IDEMPOTENCY_EXEMPT_PREFIXES)
        ):
            key = request.headers.get("Idempotency-Key", "").strip()
            if not key or len(key) > 128:
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": {
                            "code": "IDEMPOTENCY_KEY_REQUIRED",
                            "message": (
                                "Mutating /v1/ requests require a valid Idempotency-Key header."
                            ),
                            "detail": None,
                        }
                    },
                )
            request.state.idempotency_key = key
            idem_cache_key = f"{request.method}:{path}:{key}"
            cached = app.state.idempotency_cache.get(idem_cache_key)
            if cached is not None:
                c_status, c_body, c_ct = cached
                return Response(
                    content=c_body,
                    status_code=c_status,
                    media_type=c_ct,
                    headers={"X-Request-ID": req_id, "X-Idempotency-Replay": "true"},
                )
            if cfg.persistence_mode == "postgres" and hasattr(app.state, "session_factory"):
                from sqlalchemy import text as _sql_text

                from app.database import set_platform_bypass as _set_bypass

                async with app.state.session_factory() as _isess:
                    await _set_bypass(_isess, True)
                    _ires = await _isess.execute(
                        _sql_text(
                            "SELECT response_status, response_body FROM idempotency_keys "
                            "WHERE key = :k LIMIT 1"
                        ),
                        {"k": idem_cache_key},
                    )
                    _irow = _ires.mappings().first()
                    if _irow is not None and _irow["response_body"] is not None:
                        return JSONResponse(
                            status_code=int(_irow["response_status"]),
                            content=_irow["response_body"],
                            headers={"X-Request-ID": req_id, "X-Idempotency-Replay": "true"},
                        )

        response = await call_next(request)
        if (
            request.method in _MUTATING_METHODS
            and path.startswith("/v1/")
            and not path.startswith(_IDEMPOTENCY_EXEMPT_PREFIXES)
            and 200 <= response.status_code < 300
        ):
            idem_key = getattr(request.state, "idempotency_key", None)
            if idem_key:
                body_chunks = [chunk async for chunk in response.body_iterator]
                raw_body = b"".join(body_chunks)
                ct = response.headers.get("content-type", "application/json")
                app.state.idempotency_cache[f"{request.method}:{path}:{idem_key}"] = (
                    response.status_code,
                    raw_body,
                    ct,
                )
                if cfg.persistence_mode == "postgres" and hasattr(app.state, "session_factory"):
                    try:
                        parsed_json = json.loads(raw_body.decode("utf-8"))
                    except Exception:
                        parsed_json = None
                    if parsed_json is not None:
                        from sqlalchemy import text as _sql_text

                        from app.database import set_platform_bypass as _set_bypass

                        async with app.state.session_factory() as _isess:
                            await _set_bypass(_isess, True)
                            await _isess.execute(
                                _sql_text(
                                    "INSERT INTO idempotency_keys "
                                    "(key, request_hash, response_status, response_body) "
                                    "VALUES (:k, :rh, :rs, CAST(:rb AS jsonb)) "
                                    "ON CONFLICT (key) DO NOTHING"
                                ),
                                {
                                    "k": f"{request.method}:{path}:{idem_key}",
                                    "rh": hashlib.sha256(
                                        f"{request.method}:{path}:{idem_key}".encode()
                                    ).hexdigest(),
                                    "rs": response.status_code,
                                    "rb": json.dumps(parsed_json),
                                },
                            )
                            await _isess.commit()
                response = Response(
                    content=raw_body,
                    status_code=response.status_code,
                    headers=dict(response.headers),
                    media_type=ct,
                )
        response.headers["X-Request-ID"] = req_id
        if path.startswith("/v1/"):
            response.headers.setdefault("X-API-Version", "v1")

        duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        logging.getLogger("shravancare.http").info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": req_id,
                    "method": request.method,
                    "path": path,
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                }
            )
        )

        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        if cfg.app_env in ("staging", "production"):
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains; preload"
            )
        return response

    app.state.settings = cfg
    container = build_container(cfg)
    app.state.container = container

    audit_service = AuditService()
    core_service = CoreService(audit_sink=audit_service)
    expansion_service = ExpansionService(audit_sink=audit_service, auto_outreach_enabled=False)
    institutional_pricing_service = InstitutionalPricingService(audit_sink=audit_service)
    gst_invoice_service = GstInvoiceService()

    platform_seed_actor = UUID("00000000-0000-0000-0000-000000000001")
    platform_tenant_id = UUID("00000000-0000-0000-0000-000000000010")
    platform_tenant = core_service.create_tenant(
        name="ShravnCare Platform",
        kind=TenantKind.PLATFORM,
        region_code="tricity",
        actor_user_id=platform_seed_actor,
        actor_role="system",
        tenant_id=platform_tenant_id,
    )
    document_service = DocumentService(container.storage)
    otp_service = OtpService(
        container.sms,
        otp_store=otp_store if cfg.persistence_mode == "postgres" else None,
    )
    jwt_service = JwtService(
        secret=cfg.jwt_secret,
        access_expire_minutes=cfg.jwt_access_token_expire_minutes,
        refresh_expire_days=cfg.jwt_refresh_token_expire_days,
    )
    identity_service = IdentityService(
        otp_service=otp_service,
        jwt_service=jwt_service,
        platform_tenant_id=platform_tenant.id,
        audit_sink=audit_service,
        oauth_port=container.oauth,
    )
    notifications_service = NotificationsService(
        sms_port=container.sms,
        push_port=container.push,
        email_port=container.email,
        whatsapp_port=container.whatsapp,
    )
    notification_consumer = NotificationOutboxConsumer(notifications_service=notifications_service)

    ledger = DoubleEntryLedger()
    razorpay_client = RazorpayClient(container.payment)
    webhook_processor = WebhookProcessor(
        razorpay_client=razorpay_client,
        ledger=ledger,
        webhook_secret=cfg.razorpay_webhook_secret,
    )
    billing_service = BillingService(
        ledger=ledger,
        razorpay_client=razorpay_client,
        webhook_processor=webhook_processor,
        gst_invoice_service=gst_invoice_service,
        audit_sink=audit_service,
    )
    seva_service = SevaService(
        transport_port=container.transport_partner,
        whatsapp_port=container.whatsapp,
        audit_sink=audit_service,
        otp_secret=cfg.jwt_secret,
    )
    seva_phase2_service = SevaPhase2Service(signing_secret=cfg.jwt_secret)

    def _is_cert_dispatch_paused(tid: UUID, prac_id: UUID) -> bool:
        return seva_phase2_service.evaluate_practitioner(
            tenant_id=tid, practitioner_id=prac_id
        ).dispatch_paused_cert_expiry

    def _tier_multiplier_bp(tid: UUID, prac_id: UUID) -> int:
        return seva_phase2_service.evaluate_practitioner(
            tenant_id=tid, practitioner_id=prac_id
        ).pay_multiplier_bp

    def _on_seva_visit_completed(visit: object) -> None:
        from app.modules.billing.gig_ledger import GigRole, GigWorkType
        from app.modules.seva.schemas import CareVisitDTO

        if not isinstance(visit, CareVisitDTO) or visit.assigned_practitioner_id is None:
            return
        try:
            seva_phase2_service.accrue_visit_credit(
                tenant_id=visit.tenant_id,
                practitioner_id=visit.assigned_practitioner_id,
                visit_id=visit.id,
            )
        except Exception as exc:
            logging.getLogger("shravancare.api").warning(
                "upskilling_credit_accrual_skipped: %s", exc
            )
        try:
            billing_service.gig_ledger.record_service_fee(
                tenant_id=visit.tenant_id,
                practitioner_id=visit.assigned_practitioner_id,
                practitioner_role=GigRole.RN,
                work_type=GigWorkType.GEOFENCED_NURSING_VISIT,
                clinical_artifact_id=str(visit.id),
                clinical_artifact_type="care_visit",
                biowaste_proof_verified=bool(
                    visit.biowaste_photo_key or not visit.generates_biowaste
                ),
                gross_fee_paise=visit.payout_paise,
            )
        except Exception as exc:
            logging.getLogger("shravancare.api").warning("gig_ledger_autopost_skipped: %s", exc)

    seva_service.visits._cert_expiry_checker = _is_cert_dispatch_paused
    seva_service.visits._tier_multiplier_provider = _tier_multiplier_bp
    seva_service.visits._on_visit_completed = _on_seva_visit_completed

    reporting_service = ReportingService(
        seva_service=seva_service,
        billing_service=billing_service,
    )

    def _branch_metrics(tid: UUID) -> BranchMetricsSnapshot:
        visits = seva_service.visits.list_visits(tid)
        completed = sum(1 for v in visits if v.status.value == "completed")
        escalations = seva_service.emergency.list_escalations(tenant_id=tid)
        open_esc = sum(1 for e in escalations if e.status.value != "completed")
        seva_subs = sum(1 for s in seva_service.subscriptions._subs.values() if s.tenant_id == tid)
        return BranchMetricsSnapshot(
            tenant_id=tid,
            total_bookings=len(visits),
            completed_bookings=completed,
            active_sanitization_holds=open_esc,
            seva_enrollments=seva_subs,
        )

    org_group_service = OrgGroupService(branch_metrics_provider=_branch_metrics)
    reconciliation_service = ReconciliationService(
        payment_port=container.payment,
        audit_sink=audit_service,
    )
    realtime_gateway = RealtimeGateway(
        pubsub=realtime_pubsub,
        identity_service=identity_service,
    )

    app.state.rate_limiter = rate_limiter
    app.state.jti_denylist = jti_denylist
    app.state.idempotency_cache = {}
    app.state.storage_port = container.storage
    app.state.audit_repo = AuditRepo()
    app.state.core_repo = CoreRepo()
    app.state.identity_repo = IdentityRepo()
    app.state.billing_repo = BillingRepo()
    app.state.notifications_repo = NotificationsRepo()
    app.state.reporting_repo = ReportingRepo()
    app.state.seva_repo = SevaRepo()
    app.state.seva_phase2_repo = SevaPhase2Repo()

    app.state.audit_service = audit_service
    app.state.core_service = core_service
    app.state.org_group_service = org_group_service
    app.state.expansion_service = expansion_service
    app.state.institutional_pricing_service = institutional_pricing_service
    app.state.gst_invoice_service = gst_invoice_service
    app.state.document_service = document_service
    app.state.identity_service = identity_service
    app.state.notifications_service = notifications_service
    app.state.notification_consumer = notification_consumer
    app.state.ledger = ledger
    app.state.billing_service = billing_service
    app.state.reporting_service = reporting_service
    app.state.seva_service = seva_service
    app.state.seva_phase2_service = seva_phase2_service
    app.state.reconciliation_service = reconciliation_service
    app.state.realtime_pubsub = realtime_pubsub
    app.state.realtime_gateway = realtime_gateway

    app.include_router(identity_router)
    app.include_router(privacy_router)
    app.include_router(core_router, dependencies=[Depends(require_auth)])
    app.include_router(public_growth_router)
    app.include_router(growth_router, dependencies=[Depends(require_auth)])
    app.include_router(support_router, dependencies=[Depends(require_auth)])
    app.include_router(seva_router)
    app.include_router(seva_phase2_router)
    app.include_router(billing_router)
    app.include_router(reporting_router)
    app.include_router(realtime_router)

    @app.get("/healthz", tags=["ops"])
    async def healthz() -> dict[str, str]:
        return {"status": "ok", "version": cfg.app_version}

    @app.get("/readyz", tags=["ops"])
    async def readyz() -> dict[str, str]:
        if cfg.persistence_mode == "postgres":
            from sqlalchemy import text

            async with app.state.session_factory() as session:
                await session.execute(text("SELECT 1"))
            if isinstance(rate_limiter, RedisRateLimiter):
                await rate_limiter.ping()
        return {
            "status": "ready",
            "env": cfg.app_env,
            "persistence_mode": cfg.persistence_mode,
            "platform": "shravan_care",
        }

    @app.get("/v1/health", tags=["ops"])
    async def v1_health() -> dict[str, str | int]:
        return {
            "status": "ok",
            "version": cfg.app_version,
            "platform": "shravan_care",
            "ws_connections": realtime_gateway.active_connections,
        }

    return app


app = create_app()
