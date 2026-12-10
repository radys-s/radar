from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import Settings
from app.db.models import AccessInvite
from conftest import build_test_app


@pytest.mark.asyncio
async def test_first_run_bootstrap_is_loopback_only_and_one_time(
    anonymous_api_client,
) -> None:
    status = await anonymous_api_client.get("/api/v1/auth/bootstrap/status")
    assert status.status_code == 200
    assert status.json()["bootstrap_required"] is True

    created = await anonymous_api_client.post(
        "/api/v1/auth/bootstrap",
        json={
            "username": "Owner",
            "display_name": "Local Owner",
            "password": "a-unique-local-password",
        },
    )
    assert created.status_code == 201
    assert created.json()["user"]["username"] == "owner"
    assert created.json()["user"]["role"] == "admin"
    assert "HttpOnly" in created.headers["set-cookie"]
    assert "SameSite=strict" in created.headers["set-cookie"]
    assert (await anonymous_api_client.get("/api/v1/auth/bootstrap/status")).json()[
        "bootstrap_required"
    ] is False

    duplicate = await anonymous_api_client.post(
        "/api/v1/auth/bootstrap",
        json={
            "username": "second",
            "display_name": "Second",
            "password": "another-local-password",
        },
    )
    assert duplicate.status_code == 409


@pytest.mark.asyncio
async def test_session_csrf_and_role_protection(api_client) -> None:
    me = await api_client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["user"]["role"] == "admin"

    missing_csrf = await api_client.post(
        "/api/v1/zones",
        headers={"X-CSRF-Token": ""},
        json={
            "schema_version": "1.0",
            "name": "Pokoj",
            "x": 0,
            "y": 0,
            "width": 1,
            "height": 1,
        },
    )
    assert missing_csrf.status_code == 403
    assert missing_csrf.json()["detail"] == "invalid CSRF token"

    bad_origin = await api_client.post(
        "/api/v1/zones",
        headers={"Origin": "https://attacker.example"},
        json={
            "schema_version": "1.0",
            "name": "Pokoj",
            "x": 0,
            "y": 0,
            "width": 1,
            "height": 1,
        },
    )
    assert bad_origin.status_code == 403


@pytest.mark.asyncio
async def test_access_request_approval_and_single_use_invite(
    api_client,
    anonymous_api_client,
) -> None:
    created = await anonymous_api_client.post(
        "/api/v1/access-requests",
        json={"name": "Jana", "reason": "Chci sledovat stav zařízení."},
    )
    assert created.status_code == 201
    created_body = created.json()
    status_code = created_body["status_code"]
    assert len(status_code) >= 32

    pending = await anonymous_api_client.get(
        f"/api/v1/access-requests/status/{status_code}"
    )
    assert pending.status_code == 200
    assert pending.json()["status"] == "pending"
    assert pending.json()["invite_token"] is None

    admin_list = await api_client.get(
        "/api/v1/admin/access-requests",
        params={"status_filter": "pending"},
    )
    assert admin_list.status_code == 200
    item = admin_list.json()["items"][0]
    assert item["reason"] == "Chci sledovat stav zařízení."

    approved = await api_client.post(
        f"/api/v1/admin/access-requests/{item['id']}/approve"
    )
    assert approved.status_code == 200
    assert approved.json()["request"]["status"] == "approved"

    ready = await anonymous_api_client.get(
        f"/api/v1/access-requests/status/{status_code}"
    )
    assert ready.json()["invite_token"] == status_code

    accepted = await anonymous_api_client.post(
        "/api/v1/auth/invites/accept",
        json={
            "token": status_code,
            "username": "jana",
            "password": "jana-private-password",
        },
    )
    assert accepted.status_code == 200
    viewer_csrf = accepted.json()["csrf_token"]
    assert accepted.json()["user"]["role"] == "viewer"
    assert (await anonymous_api_client.get("/api/v1/devices")).status_code == 200

    forbidden = await anonymous_api_client.post(
        f"/api/v1/admin/access-requests/{item['id']}/reject",
        headers={"X-CSRF-Token": viewer_csrf},
    )
    assert forbidden.status_code == 403

    reused = await anonymous_api_client.post(
        "/api/v1/auth/invites/accept",
        json={
            "token": status_code,
            "username": "jana2",
            "password": "jana-private-password-2",
        },
    )
    assert reused.status_code == 404
    claimed = await anonymous_api_client.get(
        f"/api/v1/access-requests/status/{status_code}"
    )
    assert claimed.json()["status"] == "claimed"
    assert claimed.json()["invite_token"] is None


@pytest.mark.asyncio
async def test_rejected_request_never_gets_an_invite(
    api_client,
    anonymous_api_client,
) -> None:
    created = (
        await anonymous_api_client.post(
            "/api/v1/access-requests",
            json={"name": "Petr", "reason": "Potřebuji pouze náhled."},
        )
    ).json()
    item = (
        await api_client.get(
            "/api/v1/admin/access-requests",
            params={"status_filter": "pending"},
        )
    ).json()["items"][0]
    rejected = await api_client.post(
        f"/api/v1/admin/access-requests/{item['id']}/reject"
    )
    assert rejected.status_code == 200
    status_response = await anonymous_api_client.get(
        f"/api/v1/access-requests/status/{created['status_code']}"
    )
    assert status_response.json()["status"] == "rejected"
    assert status_response.json()["invite_token"] is None


@pytest.mark.asyncio
async def test_expired_invite_is_not_accepted(
    api_client,
    anonymous_api_client,
    test_app,
) -> None:
    created = (
        await anonymous_api_client.post(
            "/api/v1/access-requests",
            json={"name": "Eva", "reason": "Test vypršení pozvánky."},
        )
    ).json()
    item = (
        await api_client.get(
            "/api/v1/admin/access-requests",
            params={"status_filter": "pending"},
        )
    ).json()["items"][0]
    await api_client.post(f"/api/v1/admin/access-requests/{item['id']}/approve")

    async with test_app.state.session_factory() as session:
        invite = await session.scalar(select(AccessInvite))
        invite.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        await session.commit()

    accepted = await anonymous_api_client.post(
        "/api/v1/auth/invites/accept",
        json={
            "token": created["status_code"],
            "username": "eva",
            "password": "eva-private-password",
        },
    )
    assert accepted.status_code == 404


def test_auth_cookie_secure_defaults_to_true(monkeypatch) -> None:
    monkeypatch.delenv("WIFI_AUTH_COOKIE_SECURE", raising=False)
    assert Settings().auth_cookie_secure is True

    # Plain-HTTP deployments (LAN address instead of localhost) opt out
    # explicitly; local http on 127.0.0.1 does not need this.
    monkeypatch.setenv("WIFI_AUTH_COOKIE_SECURE", "false")
    assert Settings().auth_cookie_secure is False


@pytest.mark.asyncio
async def test_login_sets_secure_session_cookie(tmp_path) -> None:
    # Built from default settings, so auth_cookie_secure comes from the default.
    app = await build_test_app(tmp_path)
    assert app.state.settings.auth_cookie_secure is True

    transport = ASGITransport(app=app, client=("127.0.0.1", 45002))
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        created = await client.post(
            "/api/v1/auth/bootstrap",
            json={
                "username": "admin",
                "display_name": "Secure Admin",
                "password": "secure-cookie-password",
            },
        )
        assert created.status_code == 201
        assert "Secure" in created.headers["set-cookie"]

        login = await client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "secure-cookie-password"},
        )
        assert login.status_code == 200
        assert "Secure" in login.headers["set-cookie"]

    await app.state.database_engine.dispose()
