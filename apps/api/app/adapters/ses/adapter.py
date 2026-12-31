"""AWS SES Email production adapter implementing EmailProviderPort (ADR-007)."""

from __future__ import annotations

import asyncio

import boto3

from app.ports.email import EmailMessage, EmailReceipt


class SesEmailAdapter:
    """Production EmailProviderPort adapter backed by AWS SES (ap-south-1)."""

    def __init__(self, *, sender_email: str, region_name: str = "ap-south-1") -> None:
        if not sender_email:
            raise ValueError("SES sender_email is required")
        self._sender = sender_email
        self._client = boto3.client("ses", region_name=region_name)

    async def send_email(self, message: EmailMessage) -> EmailReceipt:
        body: dict[str, dict[str, str]] = {"Text": {"Data": message.body_text, "Charset": "UTF-8"}}
        if message.body_html is not None:
            body["Html"] = {"Data": message.body_html, "Charset": "UTF-8"}
        resp = await asyncio.to_thread(
            self._client.send_email,
            Source=self._sender,
            Destination={"ToAddresses": [message.to_address]},
            Message={
                "Subject": {"Data": message.subject, "Charset": "UTF-8"},
                "Body": body,
            },
        )
        return EmailReceipt(
            provider="ses",
            message_id=str(resp.get("MessageId", "")),
            accepted=True,
        )
