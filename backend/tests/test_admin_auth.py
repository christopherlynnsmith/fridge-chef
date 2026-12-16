"""Unit tests for stateless HMAC-SHA256 admin authentication helpers."""

from admin_auth import (
    create_admin_session_token,
    verify_admin_credentials,
    verify_admin_session_token,
)


def test_verify_admin_credentials_accepts_matching_pair():
    assert verify_admin_credentials(
        "admin",
        "super-secret-pass-123",
        expected_username="admin",
        expected_password="super-secret-pass-123",
    )


def test_verify_admin_credentials_rejects_wrong_user_pass_or_empty_secret():
    assert not verify_admin_credentials(
        "other",
        "super-secret-pass-123",
        expected_username="admin",
        expected_password="super-secret-pass-123",
    )
    assert not verify_admin_credentials(
        "admin",
        "wrong-pass",
        expected_username="admin",
        expected_password="super-secret-pass-123",
    )
    assert not verify_admin_credentials(
        "admin",
        "anything",
        expected_username="admin",
        expected_password="",
    )


def test_session_token_roundtrip_and_expiry():
    secret = "test-signing-secret"
    token = create_admin_session_token("admin", secret, ttl_seconds=600, now=1_000_000)

    # Valid within TTL
    assert verify_admin_session_token(token, secret, now=1_000_300) == "admin"

    # Expired after TTL
    assert verify_admin_session_token(token, secret, now=1_000_601) is None


def test_session_token_rejects_tampering_and_wrong_secret():
    secret = "test-signing-secret"
    token = create_admin_session_token("admin", secret, ttl_seconds=600, now=1_000_000)
    payload_part, sig_part = token.split(".")

    # Tampered signature
    tampered = f"{payload_part}.{'A' * len(sig_part)}"
    assert verify_admin_session_token(tampered, secret, now=1_000_100) is None

    # Wrong secret
    assert verify_admin_session_token(token, "different-secret", now=1_000_100) is None

    # Malformed token
    assert verify_admin_session_token("not-a-valid-token", secret, now=1_000_100) is None
    assert verify_admin_session_token(None, secret, now=1_000_100) is None
