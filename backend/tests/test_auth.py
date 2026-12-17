"""Tests for auth registration, email verification, CSRF protection, password reset, and rate limits."""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from conftest import csrf_headers, extract_token_from_email, register_verify_and_login


def test_register_verify_login_logout_flow(test_env):
    client = test_env["client"]

    # Register
    resp = client.post(
        "/api/auth/register",
        json={
            "full_name": "Sara Khan",
            "email": "sara@example.com",
            "password": "Password123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert resp.status_code == 201
    assert "dev_verification_link" not in resp.json()
    assert len(test_env["sent_emails"]) == 1

    # Duplicate email registration must return same generic message without sending email
    dup = client.post(
        "/api/auth/register",
        json={
            "full_name": "Sara Clone",
            "email": "sara@example.com",
            "password": "Password123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert dup.status_code == 201
    assert dup.json() == resp.json()
    assert len(test_env["sent_emails"]) == 1

    # Unverified user MUST be rejected at login with generic message
    login_unverified = client.post(
        "/api/auth/login",
        json={
            "email": "sara@example.com",
            "password": "Password123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert login_unverified.status_code == 401

    # Verify email via token extracted from mocked Brevo email
    token = extract_token_from_email(test_env["sent_emails"][0])
    ver = client.post("/api/auth/verify-email", json={"token": token})
    assert ver.status_code == 200
    assert ver.json()["status"] == "verified"

    # Now login succeeds and /me reports verified
    login_ok = client.post(
        "/api/auth/login",
        json={
            "email": "sara@example.com",
            "password": "Password123!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert login_ok.status_code == 200

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["is_email_verified"] is True

    # Logout requires CSRF
    bad_logout = client.post("/api/auth/logout")
    assert bad_logout.status_code == 403

    good_logout = client.post("/api/auth/logout", headers=csrf_headers(client))
    assert good_logout.status_code == 200

    # Session is revoked
    after_logout = client.get("/api/auth/me")
    assert after_logout.status_code == 401


def test_generic_login_error_and_password_reset(test_env):
    client = register_verify_and_login(test_env, "ali@example.com")

    # Wrong password vs unknown email yield identical generic message
    bad_pw = client.post(
        "/api/auth/login",
        json={
            "email": "ali@example.com",
            "password": "wrong",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    bad_email = client.post(
        "/api/auth/login",
        json={
            "email": "nobody@example.com",
            "password": "wrong",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert bad_pw.status_code == 401
    assert bad_email.status_code == 401
    assert bad_pw.json()["detail"] == bad_email.json()["detail"]

    # Forgot password + reset
    emails_before = len(test_env["sent_emails"])
    forgot = client.post(
        "/api/auth/forgot-password",
        json={"email": "ali@example.com", "turnstile_token": "test-valid-turnstile-token"},
    )
    assert forgot.status_code == 200
    assert "dev_reset_link" not in forgot.json()
    assert len(test_env["sent_emails"]) == emails_before + 1

    # Unknown email returns same generic message without sending email
    forgot_unknown = client.post(
        "/api/auth/forgot-password",
        json={"email": "unknown@example.com", "turnstile_token": "test-valid-turnstile-token"},
    )
    assert forgot_unknown.status_code == 200
    assert forgot_unknown.json()["message"] == forgot.json()["message"]
    assert len(test_env["sent_emails"]) == emails_before + 1

    reset_token = extract_token_from_email(test_env["sent_emails"][-1])
    reset = client.post(
        "/api/auth/reset-password",
        json={
            "token": reset_token,
            "new_password": "NewStrongPassword9!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert reset.status_code == 200

    # Old session was revoked on password reset
    assert client.get("/api/auth/me").status_code == 401

    # Can sign in with new password
    new_login = client.post(
        "/api/auth/login",
        json={
            "email": "ali@example.com",
            "password": "NewStrongPassword9!",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert new_login.status_code == 200


def test_login_rate_limiting(test_env):
    client = test_env["client"]
    for _ in range(20):
        r = client.post(
            "/api/auth/login",
            json={
                "email": "rate@example.com",
                "password": "bad",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )
        assert r.status_code == 401
    limited = client.post(
        "/api/auth/login",
        json={
            "email": "rate@example.com",
            "password": "bad",
            "turnstile_token": "test-valid-turnstile-token",
        },
    )
    assert limited.status_code == 429
