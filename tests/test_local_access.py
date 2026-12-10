"""Token-less dashboard access is limited to same-computer dashboard requests."""

import pytest
from fastapi.testclient import TestClient

import sentinel_config as config
from backend import main

DASHBOARD = {"X-Sentinel-Client": "dashboard"}


@pytest.fixture
def local_client(client, monkeypatch):
    """A client whose requests arrive from 127.0.0.1 with a loopback Host."""
    monkeypatch.setattr(config, "LOCAL_OPEN_ACCESS", True)
    monkeypatch.setattr(config, "LOCAL_OPEN_ACCESS_ROLE", "admin")
    with TestClient(
        main.app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 50000)
    ) as test_client:
        yield test_client


def test_local_dashboard_opens_without_token(local_client):
    me = local_client.get("/api/auth/me", headers=DASHBOARD)
    assert me.status_code == 200
    assert me.json() == {"role": "admin", "open_access": True}
    assert local_client.get("/api/alerts", headers=DASHBOARD).status_code == 200
    ticket = local_client.post("/api/auth/ws-ticket", headers=DASHBOARD)
    assert ticket.status_code == 200 and ticket.json()["ticket"]


def test_local_dashboard_can_run_operator_actions(local_client):
    response = local_client.post(
        "/api/localize/simulate",
        headers=DASHBOARD,
        json={"latitude": 12.97, "longitude": 79.16},
    )
    assert response.status_code == 200


@pytest.mark.parametrize(
    "headers",
    [
        {},  # no dashboard header: a plain cross-site form post
        {"X-Sentinel-Client": "other"},
        {**DASHBOARD, "Origin": "https://evil.example"},
        {**DASHBOARD, "Host": "sentinel.example.org"},  # DNS rebinding
        {**DASHBOARD, "X-Forwarded-For": "203.0.113.9"},  # reverse proxy
        {**DASHBOARD, "Forwarded": "for=203.0.113.9"},
        {**DASHBOARD, "Authorization": "Bearer wrong-token"},  # bad token never falls back
    ],
)
def test_local_access_refuses_unsafe_requests(local_client, headers):
    assert local_client.get("/api/auth/me", headers=headers).status_code == 401
    assert local_client.get("/api/alerts", headers=headers).status_code == 401


def test_remote_peer_needs_a_token(client):
    # The default test client is not a loopback peer.
    assert client.get("/api/auth/me", headers=DASHBOARD).status_code == 401


def test_open_access_can_be_disabled(local_client, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_OPEN_ACCESS", False)
    assert local_client.get("/api/auth/me", headers=DASHBOARD).status_code == 401


def test_open_access_role_is_configurable(local_client, monkeypatch):
    monkeypatch.setattr(config, "LOCAL_OPEN_ACCESS_ROLE", "viewer")
    assert local_client.get("/api/auth/me", headers=DASHBOARD).json()["role"] == "viewer"
    denied = local_client.post(
        "/api/detect", headers=DASHBOARD, files={"image": ("a.jpg", b"x", "image/jpeg")}
    )
    assert denied.status_code == 403


def test_token_still_works_locally(local_client):
    me = local_client.get("/api/auth/me", headers={"Authorization": "Bearer test-operator"})
    assert me.json() == {"role": "operator", "open_access": False}
