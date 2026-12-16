"""Stateless HMAC-SHA256 admin authentication helpers for /admin-recipe."""

import base64
import hashlib
import hmac
import json
import time
from typing import Optional

ADMIN_COOKIE_NAME = "fridge_chef_admin"
DEFAULT_SESSION_TTL_SECONDS = 12 * 3600  # 12 hours


def _signing_key(secret: str) -> bytes:
    """Derive a domain-separated HMAC signing key from the configured admin secret."""
    return hmac.new(
        b"fridge-chef-admin-session-v1",
        secret.encode("utf-8"),
        hashlib.sha256,
    ).digest()


def verify_admin_credentials(
    username: str,
    password: str,
    *,
    expected_username: str,
    expected_password: str,
) -> bool:
    """Verify admin username and password using constant-time comparison."""
    if not expected_password or not expected_username:
        return False
    if not username or not password:
        return False
    user_ok = hmac.compare_digest(username.strip(), expected_username.strip())
    pass_ok = hmac.compare_digest(password, expected_password)
    return user_ok and pass_ok


def create_admin_session_token(
    username: str,
    secret: str,
    *,
    ttl_seconds: int = DEFAULT_SESSION_TTL_SECONDS,
    now: Optional[int] = None,
) -> str:
    """Create a stateless, expiry-bound, HMAC-SHA256 signed session token."""
    if not secret:
        raise ValueError("Admin session secret must not be empty.")
    issued_at = int(time.time()) if now is None else int(now)
    payload = {"sub": username, "exp": issued_at + int(ttl_seconds)}
    payload_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("ascii").rstrip("=")
    sig = hmac.new(_signing_key(secret), payload_b64.encode("ascii"), hashlib.sha256).digest()
    sig_b64 = base64.urlsafe_b64encode(sig).decode("ascii").rstrip("=")
    return f"{payload_b64}.{sig_b64}"


def verify_admin_session_token(
    token: Optional[str],
    secret: str,
    *,
    now: Optional[int] = None,
) -> Optional[str]:
    """Verify a signed admin session token and return the username if valid and unexpired."""
    if not token or not secret or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    payload_b64, sig_b64 = parts
    if not payload_b64 or not sig_b64:
        return None

    expected_sig = hmac.new(
        _signing_key(secret), payload_b64.encode("ascii"), hashlib.sha256
    ).digest()
    expected_sig_b64 = base64.urlsafe_b64encode(expected_sig).decode("ascii").rstrip("=")
    if not hmac.compare_digest(sig_b64, expected_sig_b64):
        return None

    try:
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        return None

    if not isinstance(payload, dict):
        return None
    exp = payload.get("exp")
    sub = payload.get("sub")
    current_time = int(time.time()) if now is None else int(now)
    if not isinstance(exp, int) or not isinstance(sub, str) or not sub:
        return None
    if current_time > exp:
        return None
    return sub
