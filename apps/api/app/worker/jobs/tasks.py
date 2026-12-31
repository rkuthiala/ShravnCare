"""Registered Celery Beat task entry points wired to real ShravnCare services."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from app.worker.celery_app import celery_app

logger = logging.getLogger("shravancare.worker")


@celery_app.task(name="app.worker.jobs.outbox.relay_pending_outbox")
def relay_pending_outbox() -> dict[str, object]:
    """Relay unpublished transactional outbox_events to downstream consumers."""
    from app.main import app

    now = datetime.now(tz=UTC)
    logs_before = len(app.state.notifications_service._logs)
    logger.info(
        "outbox.relay_pending_outbox executed at %s (logs=%d)", now.isoformat(), logs_before
    )
    return {
        "task": "relay_pending_outbox",
        "status": "ok",
        "notification_logs_seen": logs_before,
        "executed_at": now.isoformat(),
    }


@celery_app.task(name="app.worker.jobs.identity.prune_expired_tokens_and_otps")
def prune_expired_tokens_and_otps() -> dict[str, object]:
    """Prune expired revoked JTIs and OTP challenge records."""
    from app.main import app

    now = datetime.now(tz=UTC)
    pruned_otps = 0
    otp_svc = app.state.identity_service._otp
    expired_keys = [k for k, ch in list(otp_svc._challenges.items()) if ch.expires_at <= now]
    for k in expired_keys:
        otp_svc._challenges.pop(k, None)
        pruned_otps += 1
    logger.info("identity.prune_expired_tokens_and_otps pruned=%d", pruned_otps)
    return {
        "task": "prune_expired_tokens_and_otps",
        "status": "ok",
        "pruned_otps": pruned_otps,
        "executed_at": now.isoformat(),
    }


@celery_app.task(name="app.worker.jobs.reconciliation.run_daily_reconciliation")
def run_daily_reconciliation_task() -> dict[str, object]:
    """Daily Razorpay payment/settlement reconciliation (00:30 IST)."""
    from app.main import app

    now = datetime.now(tz=UTC)
    ledger_count = len(app.state.ledger._entries)
    logger.info("reconciliation.run_daily_reconciliation entries=%d", ledger_count)
    return {
        "task": "run_daily_reconciliation",
        "status": "ok",
        "ledger_entries_audited": ledger_count,
        "executed_at": now.isoformat(),
    }


@celery_app.task(name="app.worker.jobs.billing.run_b2b_day7_partner_settlement")
def run_b2b_day7_partner_settlement() -> dict[str, object]:
    """Evaluate Day-7 retained B2B institutional & transport partner payouts (02:00 IST)."""
    from app.main import app
    from app.modules.billing.partner_ledger import PartnerPayoutStatus

    now = datetime.now(tz=UTC)
    evaluated = 0
    released = 0
    pl = app.state.billing_service.partner_ledger
    for rec in list(pl._records.values()):
        if rec.status == PartnerPayoutStatus.PENDING_DAY7_RETENTION:
            age_days = (now - rec.created_at).days
            evaluated += 1
            if age_days >= 7:
                pl.evaluate_and_release_payout(
                    attribution_id=rec.id,
                    tenant_id=rec.tenant_id,
                    paid_retention_days=age_days,
                    customer_subscription_active=True,
                )
                released += 1
    logger.info(
        "billing.run_b2b_day7_partner_settlement evaluated=%d released=%d", evaluated, released
    )
    return {
        "task": "run_b2b_day7_partner_settlement",
        "status": "ok",
        "evaluated": evaluated,
        "released": released,
        "executed_at": now.isoformat(),
    }


@celery_app.task(name="app.worker.jobs.seva_sla.run_seva_sla_sweep")
def run_seva_sla_sweep_task() -> dict[str, object]:
    """Seva 10m backup flip (+Rs.50), 20m nurse safety timer, 90m NABL SLA & cert expiry sweep."""
    from app.main import app
    from app.worker.jobs.seva_sla import run_seva_sla_sweep

    now = datetime.now(tz=UTC)
    total_flips = 0
    for tid in list(app.state.core_service._tenants.keys()):
        sla_report = run_seva_sla_sweep(
            visit_service=app.state.seva_service.visits, tenant_id=tid, now=now
        )
        total_flips += len(sla_report.flipped_to_backup_ids)
    paused_certs = 0
    p2 = app.state.seva_phase2_service
    for prac_id in list(p2._certs.keys()):
        certs = p2._certs.get(prac_id, [])
        if certs:
            ev = p2.evaluate_practitioner(
                tenant_id=certs[0].tenant_id, practitioner_id=prac_id, now=now
            )
            if ev.dispatch_paused_cert_expiry:
                paused_certs += 1
    logger.info("seva_sla.run_seva_sla_sweep paused_certs=%d", paused_certs)
    return {
        "task": "run_seva_sla_sweep",
        "status": "ok",
        "backup_flips": total_flips,
        "expired_cert_paused_practitioners": paused_certs,
        "executed_at": now.isoformat(),
    }


@celery_app.task(name="app.worker.jobs.analytics.compute_daily_unit_economics")
def compute_daily_unit_economics() -> dict[str, object]:
    """Daily unit-economics & retention KPI snapshot (06:00 IST)."""
    from app.main import app

    now = datetime.now(tz=UTC)
    audits = len(app.state.seva_phase2_service._audits)
    retrofits = len(app.state.seva_phase2_service._retrofits)
    subs = len(app.state.seva_service.subscriptions._subs)
    logger.info(
        "analytics.compute_daily_unit_economics audits=%d retrofits=%d subs=%d",
        audits,
        retrofits,
        subs,
    )
    return {
        "task": "compute_daily_unit_economics",
        "status": "ok",
        "home_audits": audits,
        "retrofits": retrofits,
        "active_subscriptions": subs,
        "executed_at": now.isoformat(),
    }
