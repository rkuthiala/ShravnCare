"""Razorpay webhook verification (constant-time HMAC) & idempotent ledger posting."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

from app.modules.billing.ledger import DoubleEntryLedger
from app.modules.billing.razorpay_client import RazorpayClient
from app.modules.billing.schemas import JournalLeg, LedgerAccountKind, WebhookProcessingResultDTO


class WebhookSignatureError(PermissionError):
    """Raised when X-Razorpay-Signature is missing or fails constant-time HMAC verification."""


class WebhookPayloadError(ValueError):
    """Raised when a webhook payload is malformed or missing required fields."""


class WebhookProcessor:
    """Verifies Razorpay webhook HMAC, deduplicates by event_id, and posts double-entry journals."""

    def __init__(
        self,
        *,
        razorpay_client: RazorpayClient,
        ledger: DoubleEntryLedger,
        webhook_secret: str,
    ) -> None:
        self._razorpay = razorpay_client
        self._ledger = ledger
        self._webhook_secret = webhook_secret
        self._processed_events: set[str] = set()

    def process_webhook(
        self,
        *,
        raw_body: bytes,
        signature: str,
        header_event_id: str | None = None,
    ) -> WebhookProcessingResultDTO:
        if not signature or not self._razorpay.verify_webhook_signature(
            raw_body=raw_body, signature=signature, secret=self._webhook_secret
        ):
            raise WebhookSignatureError("Invalid or missing Razorpay webhook signature")

        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise WebhookPayloadError("Malformed JSON webhook body") from exc
        if not isinstance(payload, dict):
            raise WebhookPayloadError("Webhook payload must be a JSON object")

        event_id = (header_event_id or str(payload.get("id") or "")).strip()
        event_type = str(payload.get("event") or "").strip()
        if not event_id or not event_type:
            raise WebhookPayloadError("Webhook missing event id or event type")

        if event_id in self._processed_events:
            return WebhookProcessingResultDTO(
                event_id=event_id, event_type=event_type, duplicate=True, handled=True
            )

        handled = False
        event_payload = (
            payload.get("payload", {}) if isinstance(payload.get("payload"), dict) else {}
        )

        if event_type in ("payment.captured", "subscription.charged"):
            entity = (
                event_payload.get("payment", {}).get("entity", {})
                if isinstance(event_payload.get("payment"), dict)
                else {}
            )
            amount_paise = int(entity.get("amount", 0))
            notes = entity.get("notes") if isinstance(entity.get("notes"), dict) else {}
            raw_tid = notes.get("tenant_id")
            if amount_paise > 0 and isinstance(raw_tid, str):
                tid = UUID(raw_tid)
                self._ledger.post_journal(
                    legs=(
                        JournalLeg(
                            account=LedgerAccountKind.PLATFORM_ESCROW,
                            tenant_id=tid,
                            debit_paise=amount_paise,
                        ),
                        JournalLeg(
                            account=LedgerAccountKind.PLATFORM_REVENUE,
                            tenant_id=tid,
                            credit_paise=amount_paise,
                        ),
                    ),
                    source_type=f"razorpay_{event_type.replace('.', '_')}",
                    source_id=uuid4(),
                )
                handled = True
        elif event_type == "refund.processed":
            entity = (
                event_payload.get("refund", {}).get("entity", {})
                if isinstance(event_payload.get("refund"), dict)
                else {}
            )
            amount_paise = int(entity.get("amount", 0))
            notes = entity.get("notes") if isinstance(entity.get("notes"), dict) else {}
            raw_tid = notes.get("tenant_id")
            if amount_paise > 0 and isinstance(raw_tid, str):
                tid = UUID(raw_tid)
                self._ledger.post_journal(
                    legs=(
                        JournalLeg(
                            account=LedgerAccountKind.PLATFORM_REVENUE,
                            tenant_id=tid,
                            debit_paise=amount_paise,
                        ),
                        JournalLeg(
                            account=LedgerAccountKind.PLATFORM_ESCROW,
                            tenant_id=tid,
                            credit_paise=amount_paise,
                        ),
                    ),
                    source_type="razorpay_refund_processed",
                    source_id=uuid4(),
                )
                handled = True
        elif event_type in (
            "subscription.authenticated",
            "subscription.halted",
            "subscription.cancelled",
            "payment.failed",
        ):
            handled = True

        self._processed_events.add(event_id)
        return WebhookProcessingResultDTO(
            event_id=event_id, event_type=event_type, duplicate=False, handled=handled
        )
