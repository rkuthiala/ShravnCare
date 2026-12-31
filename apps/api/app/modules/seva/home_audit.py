"""Pure Hexagonal Domain Core: Senior Home Safety & Fall-Risk Audit (0% Runtime AI).

Implements:
- CDC STEADI (Stay Independent 12-Item Fall-Risk Screen; >=4 => HIGH_FALL_RISK)
- HSSAT India-Adapted 8-Domain Environmental Audit -> deterministic 0-100 Safety Score
- Fixed ₹999 (99900 paise) pricing + idempotent 30-day 100% Month-1 retainer credit
- Magic-byte photo validation (JPEG/PNG/WEBP, <= 5 MB, private storage key only)
- DPDP-safe HMAC-SHA256 signed NRI Home Readiness Report token (7-day TTL, anti-IDOR)

Zero FastAPI, SQLAlchemy, Pydantic, or third-party vendor imports.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from uuid import UUID, uuid4

HOME_AUDIT_FEE_PAISE: int = 99900  # ₹999.00
RETAINER_CREDIT_WINDOW_DAYS: int = 30
MAX_PHOTO_BYTES: int = 5 * 1024 * 1024  # 5 MB
NRI_REPORT_TOKEN_TTL_SECONDS: int = 7 * 24 * 3600  # 7 days

# Official CDC STEADI 12-item weights (Items 1 & 2 = 2 pts, Items 3-12 = 1 pt; max 14)
STEADI_ITEM_WEIGHTS: dict[str, int] = {
    "fallen_past_year": 2,
    "use_cane_or_walker": 2,
    "sometimes_unsteady": 1,
    "steady_self_on_furniture": 1,
    "worried_about_falling": 1,
    "push_with_hands_to_stand": 1,
    "trouble_stepping_onto_curb": 1,
    "rush_to_toilet": 1,
    "lost_feeling_in_feet": 1,
    "medicine_makes_lightheaded": 1,
    "medicine_for_sleep_or_mood": 1,
    "often_feel_sad_or_depressed": 1,
}


class SteadiRiskBand(StrEnum):
    LOW_FALL_RISK = "LOW_FALL_RISK"
    HIGH_FALL_RISK = "HIGH_FALL_RISK"


class HssatDomain(StrEnum):
    BATHROOM = "BATHROOM"
    BEDROOM = "BEDROOM"
    HALLWAY_THRESHOLDS = "HALLWAY_THRESHOLDS"
    STAIRCASES_BALCONIES = "STAIRCASES_BALCONIES"
    KITCHEN_UTILITY = "KITCHEN_UTILITY"
    LIVING_ROOM = "LIVING_ROOM"
    ENTRANCE_STRETCHER_ACCESS = "ENTRANCE_STRETCHER_ACCESS"
    MEDICAL_POWER_BACKUP = "MEDICAL_POWER_BACKUP"


class HazardSeverity(StrEnum):
    RED = "RED"
    AMBER = "AMBER"
    GREEN = "GREEN"


class InvalidPhotoMagicBytesError(ValueError):
    """Raised when uploaded bytes do not match JPEG, PNG, or WEBP signatures or exceed size."""


class InvalidReportTokenError(ValueError):
    """Raised when an NRI report share token is malformed, forged, or expired."""


class AuditCreditError(ValueError):
    """Raised when the ₹999 audit-to-retainer credit is expired or already redeemed."""


@dataclass(frozen=True, slots=True)
class SteadiAssessment:
    score: int
    risk_band: SteadiRiskBand
    flagged_items: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class HomeAuditHazardInput:
    domain: HssatDomain
    room_label: str
    severity: HazardSeverity
    hazard_code: str
    summary: str
    recommended_fix: str
    estimated_cost_paise: int = 0
    requires_wall_anchor: bool = False


@dataclass(frozen=True, slots=True)
class HomeSafetyScoringResult:
    steadi: SteadiAssessment
    domain_scores: dict[str, int]
    safety_score: int
    red_hazard_count: int
    amber_hazard_count: int
    green_domain_count: int


@dataclass(frozen=True, slots=True)
class RetainerCreditResult:
    credit_paise: int
    net_month1_paise: int
    applied_at: datetime


@dataclass(frozen=True, slots=True)
class ValidatedPhoto:
    photo_id: UUID
    content_type: str
    extension: str
    byte_size: int
    sha256_hex: str
    storage_key: str


@dataclass(frozen=True, slots=True)
class NriReportTokenClaims:
    audit_id: UUID
    tenant_id: UUID
    household_id: UUID
    expires_at: datetime


def score_steadi(answers: dict[str, bool]) -> SteadiAssessment:
    """Deterministically score the 12-item CDC STEADI Stay Independent fall-risk screen."""
    missing = [k for k in STEADI_ITEM_WEIGHTS if k not in answers]
    if missing:
        raise ValueError(f"Missing CDC STEADI items: {', '.join(missing)}")
    unknown = [k for k in answers if k not in STEADI_ITEM_WEIGHTS]
    if unknown:
        raise ValueError(f"Unknown CDC STEADI items: {', '.join(unknown)}")

    total = 0
    flagged: list[str] = []
    for key, weight in STEADI_ITEM_WEIGHTS.items():
        if bool(answers[key]):
            total += weight
            flagged.append(key)

    band = SteadiRiskBand.HIGH_FALL_RISK if total >= 4 else SteadiRiskBand.LOW_FALL_RISK
    return SteadiAssessment(score=total, risk_band=band, flagged_items=tuple(flagged))


def score_hssat_and_safety(
    steadi_answers: dict[str, bool],
    hazards: tuple[HomeAuditHazardInput, ...],
) -> HomeSafetyScoringResult:
    """Compute deterministic 8-domain HSSAT India scores and 0-100 overall Safety Score."""
    steadi = score_steadi(steadi_answers)
    domain_scores: dict[str, int] = {d.value: 100 for d in HssatDomain}
    domain_has_issue: dict[str, bool] = {d.value: False for d in HssatDomain}
    red_count = 0
    amber_count = 0

    for hz in hazards:
        if hz.estimated_cost_paise < 0:
            raise ValueError("estimated_cost_paise must be non-negative")
        key = hz.domain.value
        if hz.severity == HazardSeverity.RED:
            red_count += 1
            domain_has_issue[key] = True
            domain_scores[key] = max(0, domain_scores[key] - 35)
        elif hz.severity == HazardSeverity.AMBER:
            amber_count += 1
            domain_has_issue[key] = True
            domain_scores[key] = max(0, domain_scores[key] - 15)

    avg_domain_score = sum(domain_scores.values()) // len(HssatDomain)
    steadi_penalty = 10 if steadi.risk_band == SteadiRiskBand.HIGH_FALL_RISK else 0
    safety_score = max(0, min(100, avg_domain_score - steadi_penalty))
    green_domain_count = sum(1 for has_issue in domain_has_issue.values() if not has_issue)

    return HomeSafetyScoringResult(
        steadi=steadi,
        domain_scores=domain_scores,
        safety_score=safety_score,
        red_hazard_count=red_count,
        amber_hazard_count=amber_count,
        green_domain_count=green_domain_count,
    )


def apply_retainer_credit(
    *,
    audit_completed_at: datetime,
    subscribed_at: datetime,
    already_credited: bool,
    retainer_month1_paise: int,
) -> RetainerCreditResult:
    """Apply the ₹999 (99900 paise) single-use credit to a Month-1 Elder Care Retainer."""
    if already_credited:
        raise AuditCreditError("AUDIT_CREDIT_ALREADY_USED")
    if retainer_month1_paise <= 0:
        raise AuditCreditError("INVALID_RETAINER_AMOUNT")

    delta = subscribed_at - audit_completed_at
    if delta < timedelta(0) or delta > timedelta(days=RETAINER_CREDIT_WINDOW_DAYS):
        raise AuditCreditError("AUDIT_CREDIT_WINDOW_EXPIRED")

    credit_paise = min(HOME_AUDIT_FEE_PAISE, retainer_month1_paise)
    return RetainerCreditResult(
        credit_paise=credit_paise,
        net_month1_paise=retainer_month1_paise - credit_paise,
        applied_at=subscribed_at,
    )


def detect_image_magic_bytes(data: bytes) -> tuple[str, str]:
    """Inspect raw binary magic bytes to identify JPEG, PNG, or WEBP strictly."""
    if not data:
        raise InvalidPhotoMagicBytesError("PHOTO_EMPTY")
    if len(data) > MAX_PHOTO_BYTES:
        raise InvalidPhotoMagicBytesError("PHOTO_EXCEEDS_5MB_LIMIT")
    if data[:3] == b"\xff\xd8\xff":
        return ("image/jpeg", "jpg")
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return ("image/png", "png")
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ("image/webp", "webp")
    raise InvalidPhotoMagicBytesError("UNSUPPORTED_IMAGE_MAGIC_BYTES")


def validate_and_key_private_photo(
    *,
    tenant_id: UUID,
    scope: str,
    entity_id: UUID,
    raw_bytes: bytes,
    original_filename: str = "",
) -> ValidatedPhoto:
    """Validate photo bytes via magic signature and generate a private-bucket storage key."""
    lowered = original_filename.lower()
    if "http://" in lowered or "https://" in lowered or ".." in lowered:
        raise InvalidPhotoMagicBytesError("EXTERNAL_URL_OR_PATH_TRAVERSAL_REJECTED")
    content_type, ext = detect_image_magic_bytes(raw_bytes)
    photo_id = uuid4()
    sha256_hex = hashlib.sha256(raw_bytes).hexdigest()
    storage_key = f"private/tenants/{tenant_id}/{scope}/{entity_id}/{photo_id}.{ext}"
    return ValidatedPhoto(
        photo_id=photo_id,
        content_type=content_type,
        extension=ext,
        byte_size=len(raw_bytes),
        sha256_hex=sha256_hex,
        storage_key=storage_key,
    )


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def issue_nri_report_token(
    *,
    audit_id: UUID,
    tenant_id: UUID,
    household_id: UUID,
    secret: str,
    ttl_seconds: int = NRI_REPORT_TOKEN_TTL_SECONDS,
    now: datetime | None = None,
) -> tuple[str, datetime]:
    """Issue a DPDP-safe HMAC-SHA256 signed NRI Home Readiness Report token (7-day TTL)."""
    if not secret or len(secret) < 16:
        raise ValueError("Signing secret must be at least 16 characters")
    if ttl_seconds <= 0 or ttl_seconds > NRI_REPORT_TOKEN_TTL_SECONDS:
        raise ValueError("ttl_seconds must be within 1..604800 seconds (max 7 days)")

    issued_at = now or datetime.now(UTC)
    expires_at = issued_at + timedelta(seconds=ttl_seconds)
    payload = {
        "audit_id": str(audit_id),
        "tenant_id": str(tenant_id),
        "household_id": str(household_id),
        "exp": int(expires_at.timestamp()),
    }
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    sig = hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    token = f"{payload_b64}.{_b64url_encode(sig)}"
    return token, expires_at


def verify_nri_report_token(
    *,
    token: str,
    secret: str,
    now: datetime | None = None,
) -> NriReportTokenClaims:
    """Verify HMAC-SHA256 signature and TTL of an NRI report token using constant-time compare."""
    if "." not in token:
        raise InvalidReportTokenError("MALFORMED_REPORT_TOKEN")
    parts = token.split(".")
    if len(parts) != 2:
        raise InvalidReportTokenError("MALFORMED_REPORT_TOKEN")
    payload_b64, sig_b64 = parts
    expected_sig = _b64url_encode(
        hmac.new(secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).digest()
    )
    if not hmac.compare_digest(sig_b64, expected_sig):
        raise InvalidReportTokenError("INVALID_REPORT_TOKEN_SIGNATURE")

    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        audit_id = UUID(payload["audit_id"])
        tenant_id = UUID(payload["tenant_id"])
        household_id = UUID(payload["household_id"])
        exp_ts = int(payload["exp"])
    except Exception as exc:
        raise InvalidReportTokenError("CORRUPT_REPORT_TOKEN_PAYLOAD") from exc

    check_now = now or datetime.now(UTC)
    expires_at = datetime.fromtimestamp(exp_ts, tz=UTC)
    if check_now >= expires_at:
        raise InvalidReportTokenError("REPORT_TOKEN_EXPIRED")

    return NriReportTokenClaims(
        audit_id=audit_id,
        tenant_id=tenant_id,
        household_id=household_id,
        expires_at=expires_at,
    )
