"""Automated tests for Phase 5 rollover math across month boundaries, quota blocking, honest payments, and impact apps."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from conftest import csrf_headers, register_verify_and_login
from test_clips_editor_and_export import _SingleClipProvider
from test_projects_and_uploads import _upload_bytes_via_presigned

from kaatlo_api.config import Settings
from kaatlo_api.db import create_session_factory
from kaatlo_api.main import create_app
from kaatlo_api.models import BillingEvent, Subscription, UsageRecord, User
from kaatlo_api.services.billing import (
    advance_one_month,
    consume_minutes,
    get_balances,
    get_or_create_subscription,
    rollover_if_needed,
)
from kaatlo_api.services.processing import run_processing_pipeline

SAMPLE_EN_MP4 = (
    Path(__file__).resolve().parents[2]
    / "sample_videos"
    / "sample_01_english_lecture.mp4"
)


def test_advance_one_month_handles_jan_31_and_leap_years():
    jan31_2025 = datetime(2025, 1, 31, 14, 30, tzinfo=timezone.utc)
    feb28 = advance_one_month(jan31_2025)
    assert (feb28.year, feb28.month, feb28.day) == (2025, 2, 28)

    jan31_2024 = datetime(2024, 1, 31, 14, 30, tzinfo=timezone.utc)
    feb29 = advance_one_month(jan31_2024)
    assert (feb29.year, feb29.month, feb29.day) == (2024, 2, 29)

    dec15 = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)
    jan15 = advance_one_month(dec15)
    assert (jan15.year, jan15.month, jan15.day) == (2027, 1, 15)


def test_exact_rollover_carried_first_and_expires_after_one_period(test_env):
    client = register_verify_and_login(test_env, "rollover@example.com")

    # Switch to Creator (300 min) via dev test tool
    set_resp = client.post(
        "/api/billing/dev/set-plan",
        json={"plan_tier": "creator"},
        headers=csrf_headers(client),
    )
    assert set_resp.status_code == 200
    assert set_resp.json()["total_remaining_minutes"] == 300.0

    _engine, session_factory = create_session_factory(test_env["settings"])
    db = session_factory()
    try:
        user = db.query(User).filter_by(email="rollover@example.com").one()
        sub = get_or_create_subscription(db, user)

        # Period 1: use 200 out of 300 -> 100 unused
        from_c, from_cur = consume_minutes(sub, 200.0)
        assert (from_c, from_cur) == (0.0, 200.0)
        db.commit()

        # Cross into Period 2 -> 100 carries over, current resets to 300
        p2_time = sub.current_period_end + timedelta(hours=1)
        assert rollover_if_needed(db, sub, user, now=p2_time) is True
        assert get_balances(sub) == (100.0, 300.0, 400.0)

        # Spend 120 in Period 2 -> MUST spend 100 carried-over first, then 20 current
        from_c2, from_cur2 = consume_minutes(sub, 120.0)
        assert (from_c2, from_cur2) == (100.0, 20.0)
        assert get_balances(sub) == (0.0, 280.0, 280.0)

        # Now leave 50 carried-over + 300 current unused and advance another month to verify expiry
        sub.carried_over_minutes = 80.0
        sub.carried_over_used_minutes = 30.0  # 50 carried-over still unused!
        sub.current_period_used_minutes = 0.0  # 300 current unused
        db.commit()

        p3_time = sub.current_period_end + timedelta(hours=1)
        rollover_if_needed(db, sub, user, now=p3_time)
        # Unused 50 carried-over MUST expire; only Period 2's 300 current carries into Period 3
        assert get_balances(sub) == (300.0, 300.0, 600.0)
    finally:
        db.close()


def test_one_click_cancel_downgrades_to_free_at_period_end(test_env):
    client = register_verify_and_login(test_env, "cancel_me@example.com")
    client.post(
        "/api/billing/dev/set-plan",
        json={"plan_tier": "studio"},
        headers=csrf_headers(client),
    )

    cancel_resp = client.post("/api/billing/cancel", headers=csrf_headers(client))
    assert cancel_resp.status_code == 200
    data = cancel_resp.json()
    assert data["cancel_at_period_end"] is True
    assert data["plan_tier"] == "studio"
    assert any(ev["event_type"] == "subscription_cancelled" for ev in data["billing_history"])

    # Simulate passing month boundary
    _engine, session_factory = create_session_factory(test_env["settings"])
    db = session_factory()
    try:
        user = db.query(User).filter_by(email="cancel_me@example.com").one()
        sub = get_or_create_subscription(db, user)
        rollover_if_needed(db, sub, user, now=sub.current_period_end + timedelta(minutes=5))
        assert sub.plan_tier == "free"
        assert user.plan_tier == "free"
        assert get_balances(sub) == (0.0, 30.0, 30.0)
    finally:
        db.close()


def test_quota_blocks_processing_and_prevents_double_deduction(test_env):
    client = register_verify_and_login(test_env, "quota@example.com")
    project_id, _ = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=SAMPLE_EN_MP4.read_bytes(),
    )

    # First run succeeds and deducts ~0.52 min once
    _engine, session_factory = create_session_factory(test_env["settings"])
    assert (
        run_processing_pipeline(
            project_id=project_id,
            session_factory=session_factory,
            storage=test_env["storage"],
            settings=test_env["settings"],
            provider_override=_SingleClipProvider(),
        )
        == "Completed"
    )

    # Re-running (e.g., retry) must NOT double-charge minutes
    assert (
        run_processing_pipeline(
            project_id=project_id,
            session_factory=session_factory,
            storage=test_env["storage"],
            settings=test_env["settings"],
            provider_override=_SingleClipProvider(),
        )
        == "Completed"
    )

    summary = client.get("/api/billing/summary").json()
    assert len(summary["usage_records"]) == 1
    assert 0.45 <= summary["usage_records"][0]["minutes_charged"] <= 0.6

    # Exhaust remaining minutes down to 0.1 min, upload second video (~0.52 min) -> blocked with 402
    db = session_factory()
    try:
        user = db.query(User).filter_by(email="quota@example.com").one()
        sub = db.query(Subscription).filter_by(user_id=user.id).one()
        sub.current_period_used_minutes = 29.9
        db.commit()
    finally:
        db.close()

    pid_2, _ = _upload_bytes_via_presigned(
        client,
        filename="sample_01_english_lecture.mp4",
        data=SAMPLE_EN_MP4.read_bytes(),
    )
    blocked = client.post(
        f"/api/projects/{pid_2}/process",
        headers=csrf_headers(client),
    )
    assert blocked.status_code == 402
    assert "Insufficient processing minutes" in blocked.json()["detail"]


def test_unconfigured_payments_never_fake_success_and_dev_tool_blocked_in_prod(test_env):
    client = register_verify_and_login(test_env, "honest_pay@example.com")

    checkout = client.post(
        "/api/billing/checkout",
        json={"target_plan": "creator", "currency": "PKR"},
        headers=csrf_headers(client),
    )
    assert checkout.status_code == 503
    assert "Payments are not configured yet" in checkout.json()["detail"]

    # Plan stays free and no fake billing events exist
    summary = client.get("/api/billing/summary").json()
    assert summary["plan_tier"] == "free"
    assert summary["payment_provider_configured"] is False
    assert summary["billing_history"] == []

    # Verify dev/set-plan is 404 when APP_ENV=production
    prod_settings = Settings(
        APP_ENV="production",
        DATABASE_URL=test_env["settings"].database_url,
        SECRET_KEY=test_env["settings"].secret_key,
        TURNSTILE_SECRET_KEY="test-turnstile-secret-key",
        _env_file=None,
    )
    prod_app = create_app(prod_settings)
    prod_app.dependency_overrides = test_env["app"].dependency_overrides.copy()
    from kaatlo_api.config import get_settings

    prod_app.dependency_overrides[get_settings] = lambda: prod_settings

    from fastapi.testclient import TestClient

    with TestClient(prod_app) as prod_client:
        login_r = prod_client.post(
            "/api/auth/login",
            json={
                "email": "honest_pay@example.com",
                "password": "StrongPass123!",
                "turnstile_token": "test-valid-turnstile-token",
            },
        )
        assert login_r.status_code == 200
        dev_attempt = prod_client.post(
            "/api/billing/dev/set-plan",
            json={"plan_tier": "creator"},
            headers={"X-CSRF-Token": prod_client.cookies["kaatlo_csrf"]},
        )
        assert dev_attempt.status_code == 404


def test_student_educator_nonprofit_application_persists_pending_review(test_env):
    # Public anonymous submission
    anon = test_env["client"].post(
        "/api/billing/impact-applications",
        json={
            "full_name": "Ayesha Siddiqui",
            "email": "ayesha@uni.edu.pk",
            "role": "student",
            "organization": "NUST",
            "use_case": "Turning recorded CS lectures into Urdu study Shorts.",
        },
    )
    assert anon.status_code == 201
    assert anon.json()["status"] == "pending_review"

    # Authenticated user submission does NOT auto-upgrade plan
    authed = register_verify_and_login(test_env, "educator@uni.edu.pk", "Prof Bilal")
    sub_r = authed.post(
        "/api/billing/impact-applications",
        json={
            "full_name": "Prof Bilal",
            "email": "educator@uni.edu.pk",
            "role": "educator",
            "organization": "LUMS",
            "use_case": "Open courseware clips.",
        },
    )
    assert sub_r.status_code == 201
    assert sub_r.json()["status"] == "pending_review"

    summary = authed.get("/api/billing/summary").json()
    assert summary["plan_tier"] == "free"
    assert len(summary["impact_applications"]) == 1
    assert summary["impact_applications"][0]["status"] == "pending_review"


def test_overview_summary_matches_usage_log_across_plan_switches_and_rollover(test_env):
    client = register_verify_and_login(test_env, "usage_sum@example.com")
    _engine, session_factory = create_session_factory(test_env["settings"])

    db = session_factory()
    try:
        user = db.query(User).filter_by(email="usage_sum@example.com").one()
        sub = get_or_create_subscription(db, user)

        # Prior-period usage row (must NOT be included in current period sum)
        db.add(
            UsageRecord(
                user_id=user.id,
                minutes_charged=12.50,
                from_carried_over=0.0,
                from_current_period=12.50,
                llm_calls=1,
                created_at=sub.current_period_start - timedelta(days=5),
            )
        )
        # Current-period usage rows: 0.10 + 2.74 + 0.10 = 2.94 min
        for mins, offset_hours in ((0.10, 1), (2.74, 2), (0.10, 3)):
            db.add(
                UsageRecord(
                    user_id=user.id,
                    minutes_charged=mins,
                    from_carried_over=0.0,
                    from_current_period=mins,
                    llm_calls=1,
                    created_at=sub.current_period_start + timedelta(hours=offset_hours),
                )
            )
        db.commit()
    finally:
        db.close()

    # Switching plans via dev tool must preserve current-period logged usage
    r_creator = client.post(
        "/api/billing/dev/set-plan",
        json={"plan_tier": "creator"},
        headers=csrf_headers(client),
    )
    assert r_creator.status_code == 200
    r_free = client.post(
        "/api/billing/dev/set-plan",
        json={"plan_tier": "free"},
        headers=csrf_headers(client),
    )
    assert r_free.status_code == 200

    summary = client.get("/api/billing/summary").json()
    assert len(summary["usage_records"]) == 3
    sum_rows = round(sum(r["minutes_charged"] for r in summary["usage_records"]), 2)
    assert sum_rows == 2.94
    assert summary["total_used_minutes"] == 2.94
    assert summary["current_period_used_minutes"] == 2.94
    assert summary["total_remaining_minutes"] == 27.06
    assert round(
        summary["total_remaining_minutes"] + summary["total_used_minutes"], 2
    ) == round(
        summary["current_period_allowance_minutes"] + summary["carried_over_minutes"], 2
    ) == 30.0

    # Switch to Creator (300m) + 50m carried-over and add a split usage charge (50 carried + 10 current = 60m)
    r_creator_2 = client.post(
        "/api/billing/dev/set-plan",
        json={"plan_tier": "creator"},
        headers=csrf_headers(client),
    )
    assert r_creator_2.status_code == 200

    db = session_factory()
    try:
        user = db.query(User).filter_by(email="usage_sum@example.com").one()
        sub = get_or_create_subscription(db, user)
        sub.carried_over_minutes = 50.0
        db.add(
            UsageRecord(
                user_id=user.id,
                minutes_charged=60.0,
                from_carried_over=50.0,
                from_current_period=10.0,
                llm_calls=2,
                created_at=sub.current_period_start + timedelta(hours=4),
            )
        )
        db.commit()
    finally:
        db.close()

    summary2 = client.get("/api/billing/summary").json()
    sum_rows2 = round(sum(r["minutes_charged"] for r in summary2["usage_records"]), 2)
    assert sum_rows2 == 62.94
    assert summary2["total_used_minutes"] == 62.94
    assert summary2["carried_over_used_minutes"] == 50.0
    assert summary2["carried_over_remaining_minutes"] == 0.0
    assert summary2["current_period_used_minutes"] == 12.94
    assert summary2["current_period_remaining_minutes"] == 287.06
    assert summary2["total_remaining_minutes"] == 287.06
    assert round(
        summary2["total_remaining_minutes"] + summary2["total_used_minutes"], 2
    ) == round(
        summary2["current_period_allowance_minutes"] + summary2["carried_over_minutes"], 2
    ) == 350.0
