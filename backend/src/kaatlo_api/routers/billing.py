"""Usage, rollover billing, cancellation, impact applications, and modular PaymentProvider routes."""

from __future__ import annotations

from fastapi import APIRouter, Cookie, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from kaatlo_api.config import Settings, get_settings
from kaatlo_api.db import get_db
from kaatlo_api.deps import (
    SESSION_COOKIE_NAME,
    ensure_utc,
    get_current_user,
    verify_csrf,
)
from kaatlo_api.models import (
    BillingEvent,
    ImpactApplication,
    User,
    UserSession,
    utcnow,
)
from kaatlo_api.schemas import (
    BillingEventSchema,
    BillingSummaryResponse,
    CheckoutRequest,
    DevSetPlanRequest,
    ImpactApplicationRequest,
    ImpactApplicationResponse,
    PlanInfoSchema,
    UsageRecordSchema,
)
from kaatlo_api.services.billing import (
    PLANS,
    compute_period_balances,
    get_or_create_subscription,
    get_period_usage_records,
    get_plan_spec,
    sync_subscription_usage_from_records,
)
from kaatlo_api.services.payments import (
    PaymentNotConfiguredError,
    get_payment_provider,
)
from kaatlo_api.services.rate_limit import rate_limit_dependency
from kaatlo_api.services.security import hash_token

router = APIRouter(prefix="/billing", tags=["billing"])


def _get_optional_user(
    db: Session = Depends(get_db),
    session_cookie: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> User | None:
    if not session_cookie:
        return None
    sess = db.execute(
        select(UserSession).where(UserSession.token_hash == hash_token(session_cookie))
    ).scalar_one_or_none()
    if (
        sess is None
        or sess.revoked_at is not None
        or ensure_utc(sess.expires_at) <= utcnow()
    ):
        return None
    return db.get(User, sess.user_id)


def _build_summary(db: Session, user: User, settings: Settings) -> BillingSummaryResponse:
    sub = get_or_create_subscription(db, user)
    total_used, carried_used, current_used = sync_subscription_usage_from_records(
        db, sub, force_exact=True
    )
    carried_rem, current_rem, total_rem = compute_period_balances(
        sub.current_period_allowance_minutes,
        sub.carried_over_minutes,
        total_used,
        carried_used,
    )
    spec = get_plan_spec(sub.plan_tier)
    provider = get_payment_provider(settings)

    history = list(
        db.execute(
            select(BillingEvent)
            .where(BillingEvent.user_id == user.id)
            .order_by(BillingEvent.created_at.desc())
            .limit(30)
        )
        .scalars()
        .all()
    )
    usage_rows = get_period_usage_records(db, sub)
    usage_items = [
        UsageRecordSchema(
            id=rec.id,
            project_id=rec.project_id,
            project_title=project_title,
            minutes_charged=rec.minutes_charged,
            from_carried_over=rec.from_carried_over,
            from_current_period=rec.from_current_period,
            transcription_seconds=rec.transcription_seconds,
            llm_calls=rec.llm_calls,
            created_at=rec.created_at,
        )
        for rec, project_title in usage_rows
    ]
    apps = list(
        db.execute(
            select(ImpactApplication)
            .where(
                (ImpactApplication.user_id == user.id)
                | (ImpactApplication.email == user.email)
            )
            .order_by(ImpactApplication.created_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )

    return BillingSummaryResponse(
        plan_tier=sub.plan_tier,
        plan_name=spec.name,
        status=sub.status,
        current_period_start=sub.current_period_start,
        current_period_end=sub.current_period_end,
        current_period_allowance_minutes=sub.current_period_allowance_minutes,
        current_period_used_minutes=current_used,
        current_period_remaining_minutes=current_rem,
        carried_over_minutes=sub.carried_over_minutes,
        carried_over_used_minutes=carried_used,
        carried_over_remaining_minutes=carried_rem,
        total_used_minutes=total_used,
        total_remaining_minutes=total_rem,
        cancel_at_period_end=sub.cancel_at_period_end,
        cancelled_at=sub.cancelled_at,
        payment_provider=provider.name,
        payment_provider_configured=provider.is_configured,
        dev_tools_enabled=settings.app_env in ("development", "test"),
        plans=[
            PlanInfoSchema(
                tier=p.tier,
                name=p.name,
                monthly_minutes=p.monthly_minutes,
                price_pkr=p.price_pkr,
                price_usd_cents=p.price_usd_cents,
                watermarked=p.watermarked,
                supports_rollover=p.supports_rollover,
            )
            for p in PLANS.values()
        ],
        billing_history=[BillingEventSchema.model_validate(h) for h in history],
        usage_records=usage_items,
        impact_applications=[ImpactApplicationResponse.model_validate(a) for a in apps],
    )


@router.get("/summary", response_model=BillingSummaryResponse)
def get_billing_summary(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BillingSummaryResponse:
    return _build_summary(db, user, settings)


@router.post("/checkout")
def create_checkout(
    payload: CheckoutRequest,
    user: User = Depends(verify_csrf),
    settings: Settings = Depends(get_settings),
):
    provider = get_payment_provider(settings)
    try:
        session = provider.create_checkout_session(
            user_id=user.id,
            user_email=user.email,
            target_plan=payload.target_plan,
            currency=payload.currency,
        )
        return {"checkout_url": session.checkout_url, "provider": session.provider}
    except PaymentNotConfiguredError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/cancel", response_model=BillingSummaryResponse)
def cancel_subscription_one_click(
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BillingSummaryResponse:
    """One-click cancellation with zero dark patterns."""
    sub = get_or_create_subscription(db, user)
    if sub.plan_tier == "free":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You are currently on the Free plan; there is no paid subscription to cancel.",
        )

    if not sub.cancel_at_period_end:
        sub.cancel_at_period_end = True
        sub.cancelled_at = utcnow()
        db.add(
            BillingEvent(
                user_id=user.id,
                event_type="subscription_cancelled",
                plan_tier=sub.plan_tier,
                amount_usd_cents=0,
                amount_pkr=0,
                description=f"One-click cancellation scheduled for end of period ({sub.plan_tier}).",
                is_test_event=False,
            )
        )
        db.commit()

    return _build_summary(db, user, settings)


@router.post("/downgrade-free", response_model=BillingSummaryResponse)
def downgrade_to_free(
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BillingSummaryResponse:
    sub = get_or_create_subscription(db, user)
    if sub.plan_tier != "free":
        sub.plan_tier = "free"
        user.plan_tier = "free"
        sub.cancel_at_period_end = False
        sub.current_period_allowance_minutes = PLANS["free"].monthly_minutes
        sub.carried_over_minutes = 0.0
        sync_subscription_usage_from_records(db, sub, force_exact=True)
        db.add(
            BillingEvent(
                user_id=user.id,
                event_type="downgraded_to_free",
                plan_tier="free",
                amount_usd_cents=0,
                amount_pkr=0,
                description="Switched to Free plan.",
                is_test_event=False,
            )
        )
        db.commit()
    return _build_summary(db, user, settings)


@router.post(
    "/impact-applications",
    response_model=ImpactApplicationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_dependency("impact_app", limit=15, window_seconds=300))],
)
def submit_impact_application(
    payload: ImpactApplicationRequest,
    db: Session = Depends(get_db),
    optional_user: User | None = Depends(_get_optional_user),
) -> ImpactApplicationResponse:
    """
    Persist a Student / Educator / Nonprofit discount application for manual review.
    Never auto-approves or upgrades the user's plan automatically.
    """
    app_row = ImpactApplication(
        user_id=optional_user.id if optional_user else None,
        full_name=payload.full_name.strip(),
        email=payload.email.strip().lower(),
        role=payload.role,
        organization=payload.organization.strip(),
        use_case=payload.use_case.strip() if payload.use_case else None,
        status="pending_review",
    )
    db.add(app_row)
    db.commit()
    db.refresh(app_row)
    return ImpactApplicationResponse.model_validate(app_row)


@router.post("/dev/set-plan", response_model=BillingSummaryResponse)
def dev_only_set_plan(
    payload: DevSetPlanRequest,
    user: User = Depends(verify_csrf),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> BillingSummaryResponse:
    """
    Development/testing-only plan setter (disabled in production).
    Allows testing paid plans, watermark removal, rollover, and one-click cancellation
    without faking a real payment checkout.
    """
    if settings.app_env not in ("development", "test"):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found.")

    sub = get_or_create_subscription(db, user)
    spec = get_plan_spec(payload.plan_tier)
    sub.plan_tier = spec.tier
    user.plan_tier = spec.tier
    sub.current_period_allowance_minutes = spec.monthly_minutes
    if not spec.supports_rollover:
        sub.carried_over_minutes = 0.0
    sub.cancel_at_period_end = False
    sub.cancelled_at = None
    sync_subscription_usage_from_records(db, sub, force_exact=True)

    db.add(
        BillingEvent(
            user_id=user.id,
            event_type="dev_test_plan_set",
            plan_tier=spec.tier,
            amount_usd_cents=0,
            amount_pkr=0,
            description=(
                f"[DEV TEST TOOL] Plan set to {spec.name} ({spec.monthly_minutes:.0f} min) "
                "for testing (current-period usage preserved)."
            ),
            is_test_event=True,
        )
    )
    db.commit()
    return _build_summary(db, user, settings)
