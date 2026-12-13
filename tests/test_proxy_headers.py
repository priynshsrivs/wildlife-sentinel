"""Rate limits must be keyed on the real peer, not a client-chosen X-Forwarded-For.

uvicorn trusts X-Forwarded-For from loopback peers by default, and every
request reaches the backend from 127.0.0.1 (directly or through the Vite
proxy), so the services are started with proxy headers turned off.
"""

import asyncio
from pathlib import Path

import pytest
import uvicorn
from starlette.requests import Request
from uvicorn.main import main as uvicorn_cli

from backend.security import rate_key
from scripts.launch import uvicorn_command

SPOOFED = "203.0.113.9"


def peer_seen_by_rate_limiter(proxy_headers):
    """Send one loopback request carrying a spoofed X-Forwarded-For through
    uvicorn's own app wrapping and return the rate-limit key the app sees."""
    seen = {}

    async def probe(scope, receive, send):
        seen["key"] = rate_key(Request(scope))
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    config = uvicorn.Config(probe, proxy_headers=proxy_headers, lifespan="off")
    config.load()
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": "/api/stats",
        "raw_path": b"/api/stats",
        "query_string": b"",
        "root_path": "",
        "headers": [
            (b"host", b"127.0.0.1:8000"),
            (b"x-forwarded-for", SPOOFED.encode()),
        ],
        "client": ("127.0.0.1", 50123),
        "server": ("127.0.0.1", 8000),
    }

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        pass

    asyncio.run(config.loaded_app(scope, receive, send))
    return seen["key"]


def test_uvicorn_default_would_trust_spoofed_forwarded_for():
    # Guards the premise: if uvicorn stops trusting loopback proxies by
    # default, this fails and the flag below can be revisited.
    assert peer_seen_by_rate_limiter(proxy_headers=True) == SPOOFED


def test_rate_limit_key_ignores_spoofed_forwarded_for_without_proxy_headers():
    assert peer_seen_by_rate_limiter(proxy_headers=False) == "127.0.0.1"


@pytest.mark.parametrize(
    "app", ["backend.main:app", "ai_service.audio.audio_api:app"]
)
def test_launcher_starts_services_with_proxy_headers_disabled(app):
    command = uvicorn_command(app, 8000, "--no-access-log")
    assert command[1:3] == ["-m", "uvicorn"]
    context = uvicorn_cli.make_context("uvicorn", command[3:])
    assert context.params["proxy_headers"] is False
    assert context.params["host"] == "127.0.0.1"


def test_launcher_uses_the_hardened_command_for_every_uvicorn_service():
    source = (Path(__file__).resolve().parents[1] / "scripts" / "launch.py").read_text(encoding="utf-8")
    assert source.count("uvicorn_command(") == 3  # definition + backend + audio
    assert '"-m", "uvicorn"' in source.split("def uvicorn_command", 1)[1].split("def ", 1)[0]
    assert source.count('"-m", "uvicorn"') == 1
