"""Role scoped bearer credentials; fail closed if deployment has no credentials."""

import hmac
import re
import time
import secrets
import threading
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import sentinel_config as config
from sentinel_config import API_TOKENS, SERVICE_TOKEN

bearer = HTTPBearer(auto_error=False)
ROLES = {"viewer": 0, "operator": 1, "admin": 2}
tickets = {}
ticket_lock = threading.Lock()


def token_role(token):
    if (
        not isinstance(token, str)
        or not token
        or not token.isascii()
        or len(token) > 4096
    ):
        return None
    for role, expected in API_TOKENS.items():
        if expected and expected.isascii() and hmac.compare_digest(token, expected):
            return role
    if (
        SERVICE_TOKEN
        and SERVICE_TOKEN.isascii()
        and hmac.compare_digest(token, SERVICE_TOKEN)
    ):
        return "service"
    return None


LOOPBACK_CLIENTS = {"127.0.0.1", "::1", "localhost"}
LOOPBACK_HOST = re.compile(r"^(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")
LOOPBACK_ORIGIN = re.compile(r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$")
DASHBOARD_HEADER = "x-sentinel-client"
FORWARDING_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip")


def local_role(client_host, headers):
    """Role for a token-less dashboard request made on this computer, else None.

    ``headers`` maps lower-case header names to values. Every condition must
    hold: open access enabled, a loopback peer and Host (no DNS rebinding),
    no reverse-proxy forwarding headers (a proxy on this host would otherwise
    make remote users look local), a loopback Origin when one is sent, and
    the dashboard header, which cross-site pages cannot add without a CORS
    preflight that the backend refuses.
    """
    if not config.LOCAL_OPEN_ACCESS or client_host not in LOOPBACK_CLIENTS:
        return None
    if headers.get(DASHBOARD_HEADER) != "dashboard":
        return None
    if not LOOPBACK_HOST.match(headers.get("host", "")):
        return None
    if any(headers.get(name) for name in FORWARDING_HEADERS):
        return None
    origin = headers.get("origin")
    if origin and not LOOPBACK_ORIGIN.match(origin):
        return None
    return config.LOCAL_OPEN_ACCESS_ROLE


def identity(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
):
    role = token_role(credentials.credentials if credentials else "")
    if role is None and not credentials:
        role = local_role(
            request.client.host if request.client else "", request.headers
        )
    if role is None:
        raise HTTPException(
            401, "Authentication required", headers={"WWW-Authenticate": "Bearer"}
        )
    return role


def require(minimum="viewer", service=False):
    def check(role=Depends(identity)):
        allowed = service if role == "service" else ROLES[role] >= ROLES[minimum]
        if not allowed:
            raise HTTPException(403, "Insufficient permissions")
        return role

    return check


def rate_key(request: Request):
    return request.client.host if request.client else "unknown"


def issue_ticket():
    with ticket_lock:
        now = time.monotonic()
        for key in list(tickets):
            if tickets[key] < now:
                tickets.pop(key, None)
        if len(tickets) >= 1000:
            raise HTTPException(429, "Too many pending connections")
        ticket = secrets.token_urlsafe(32)
        tickets[ticket] = now + 30
        return ticket


def consume_ticket(ticket):
    if not isinstance(ticket, str):
        return False
    with ticket_lock:
        return tickets.pop(ticket, 0) > time.monotonic()
