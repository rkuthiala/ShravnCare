"""Celery Beat schedule for ShravnCare background jobs (ADR-009)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class BeatJobSpec:
    name: str
    task: str
    schedule_type: str  # "interval_seconds" | "crontab"
    interval_seconds: int | None = None
    cron_hour: int | None = None
    cron_minute: int | None = None
    description: str = ""


BEAT_JOB_SPECS: tuple[BeatJobSpec, ...] = (
    BeatJobSpec(
        name="outbox-relay-every-5s",
        task="app.worker.jobs.outbox.relay_pending_outbox",
        schedule_type="interval_seconds",
        interval_seconds=5,
        description="Relay unpublished transactional outbox events to consumers",
    ),
    BeatJobSpec(
        name="prune-expired-jti-and-otp",
        task="app.worker.jobs.identity.prune_expired_tokens_and_otps",
        schedule_type="interval_seconds",
        interval_seconds=1800,
        description="Prune expired revoked JTIs and OTP challenge records",
    ),
    BeatJobSpec(
        name="seva-sla-sweep-every-60s",
        task="app.worker.jobs.seva_sla.run_seva_sla_sweep",
        schedule_type="interval_seconds",
        interval_seconds=60,
        description="Seva 10m backup flip, 20m nurse safety timer & 90m NABL cold-chain SLA",
    ),
    BeatJobSpec(
        name="daily-razorpay-reconciliation",
        task="app.worker.jobs.reconciliation.run_daily_reconciliation",
        schedule_type="crontab",
        cron_hour=0,
        cron_minute=30,
        description="Daily Razorpay payment/settlement reconciliation (00:30 IST)",
    ),
    BeatJobSpec(
        name="b2b-day7-partner-settlement",
        task="app.worker.jobs.billing.run_b2b_day7_partner_settlement",
        schedule_type="crontab",
        cron_hour=2,
        cron_minute=0,
        description="Evaluate Day-7 retained B2B institutional & transport payouts (02:00 IST)",
    ),
    BeatJobSpec(
        name="daily-unit-economics-snapshot",
        task="app.worker.jobs.analytics.compute_daily_unit_economics",
        schedule_type="crontab",
        cron_hour=6,
        cron_minute=0,
        description="Daily ShravnCare unit-economics & retention KPI snapshot (06:00 IST)",
    ),
)


def build_celery_beat_schedule() -> dict[str, dict[str, object]]:
    """Build Celery beat_schedule dict (using celery.schedules.crontab if celery is installed)."""
    try:
        from celery.schedules import crontab as celery_crontab
    except ImportError:
        celery_crontab = None

    schedule: dict[str, dict[str, object]] = {}
    for spec in BEAT_JOB_SPECS:
        if spec.schedule_type == "interval_seconds":
            sched_val: object = float(spec.interval_seconds or 60)
        elif celery_crontab is not None:
            sched_val = celery_crontab(hour=spec.cron_hour, minute=spec.cron_minute)
        else:
            sched_val = {"crontab": {"hour": spec.cron_hour, "minute": spec.cron_minute}}
        schedule[spec.name] = {
            "task": spec.task,
            "schedule": sched_val,
        }
    return schedule
