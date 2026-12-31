"""Google OAuth hexagonal port/adapter & anti-escalation tests (ADR-007)."""

from __future__ import annotations

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.adapters.google_oauth import GoogleOAuthAdapter
from app.main import create_app
from app.modules.identity.schemas import ActorRole
from app.ports.oauth import OAuthIdentity, OAuthProviderPort
from app.settings import Settings


def test_google_oauth_prod_adapter_contract_and_settings() -> None:
    adapter = GoogleOAuthAdapter(client_id="123456.apps.googleusercontent.com")
    assert isinstance(adapter, OAuthProviderPort)

    with pytest.raises(ValueError, match="non-empty"):
        GoogleOAuthAdapter(client_id="")
    with pytest.raises(ValueError, match="https://"):
        GoogleOAuthAdapter(client_id="cid", tokeninfo_url="http://insecure.local")

    with pytest.raises(ValueError, match="GOOGLE_OAUTH_CLIENT_ID"):
        Settings(app_env="test", google_oauth_enabled=True, google_oauth_client_id="")


def test_google_login_anti_escalation_email_verified_and_customer_dpdp() -> None:
    app = create_app(Settings(app_env="test", adapter_mode="fake"))
    client = TestClient(app)
    oauth = app.state.container.oauth
    identity = app.state.identity_service
    audit = app.state.audit_service

    staff_tenant = uuid4()
    identity.register_user(
        phone="+919876540001",
        name="Priya Coordinator",
        email="priya.care@shravncare.in",
        roles=(ActorRole.INSTITUTION_ADMIN,),
        tenant_id=staff_tenant,
    )

    oauth.register_token(
        "tok_unverified_1234567890",
        OAuthIdentity("google", "sub_unver", "priya.care@shravncare.in", False, "Priya"),
    )
    oauth.register_token(
        "tok_unknown_gmail_12345678",
        OAuthIdentity("google", "sub_unk", "stranger@gmail.com", True, "Stranger"),
    )
    oauth.register_token(
        "tok_staff_valid_1234567890",
        OAuthIdentity("google", "sub_priya", "priya.care@shravncare.in", True, "Priya"),
    )

    assert (
        client.post(
            "/v1/auth/google",
            json={"id_token": "tok_unverified_1234567890", "surface": "console"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/v1/auth/google",
            json={"id_token": "tok_unknown_gmail_12345678", "surface": "console"},
        ).status_code
        == 403
    )

    r_ok = client.post(
        "/v1/auth/google",
        json={"id_token": "tok_staff_valid_1234567890", "surface": "console"},
    )
    assert r_ok.status_code == 200
    body = r_ok.json()
    assert body["roles"] == ["institution_admin"]
    assert body["tenant_id"] == str(staff_tenant)
    assert any(a.action == "auth.google_login" for a in audit.all_records())

    me = client.get("/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.status_code == 200

    assert (
        client.post(
            "/v1/auth/google",
            json={
                "id_token": "tok_unknown_gmail_12345678",
                "surface": "customer",
                "dpdp_consent_accepted": False,
            },
        ).status_code
        == 422
    )
    r_cust = client.post(
        "/v1/auth/google",
        json={
            "id_token": "tok_unknown_gmail_12345678",
            "surface": "customer",
            "dpdp_consent_accepted": True,
        },
    )
    assert r_cust.status_code == 200
    assert r_cust.json()["roles"] == ["customer"]

    assert (
        client.post(
            "/v1/auth/google",
            json={"id_token": "tok_unknown_gmail_12345678", "surface": "console"},
        ).status_code
        == 403
    )
