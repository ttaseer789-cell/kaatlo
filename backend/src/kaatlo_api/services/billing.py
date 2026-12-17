"""Plan catalog, exact 1-period rollover logic, quota checks, and usage deduction."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kaatlo_api.deps import ensure_utc
from kaatlo_api.models import BillingEvent, Project, Subscription, UsageRecord, User, utcnow


@dataclass(frozen=True)
class PlanSpec:
    tier: str
    name: str
    monthly_minutes: float
    price_pkr: int
    price_usd_cents: int
    watermarked: bool
    supports_rollover: bool


PLANS: dict[str, PlanSpec] = {
    "free": PlanSpec(
        tier="free",
        name="Free",
        monthly_minutes=30.0,
        price_pkr=0,
        price_usd_cents=0,
        watermarked=True,
        supports_rollover=False,
    ),
    "creator": PlanSpec(
        tier="creator",
        name="Creator",
        monthly_minutes=300.0,
        price_pkr=3317,
        price_usd_cents=1200,
        watermarked=False,
        supports_rollover=True,
    ),
    "studio": PlanSpec(
        tier="studio",
        name="Studio",
        monthly_minutes=1000.0,
        price_pkr=8016,
        price_usd_cents=2900,
        watermarked=False,
        supports_rollover=True,
    ),
}


class InsufficientMinutesError(RuntimeError):
    """Raised when a user's remaining processing balance cannot cover a video."""


def advance_one_month(dt: datetime) -> datetime:
    """Advance a UTC timestamp by one calendar month, clamping day-of-month cleanly."""
    utc_dt = ensure_utc(dt)
    year = utc_dt.year
    month = utc_dt.month + 1
    if month == 13:
        month = 1
        year += 1
    last_day = calendar.monthrange(year, month)[1]
    day = min(utc_dt.day, last_day)
    return utc_dt.replace(year=year, month=month, day=day, tzinfo=timezone.utc)


def get_plan_spec(tier: str) -> PlanSpec:
    return PLANS.get(tier.lower(), PLANS["free"])


def _period_bound(db: Session, dt: datetime) -> datetime:
    """Normalize period boundaries to naive UTC on SQLite or aware UTC elsewhere."""
    utc_dt = ensure_utc(dt)
    if db.bind is not None and db.bind.dialect.name == "sqlite":
        return utc_dt.replace(tzinfo=None)
    return utc_dt


def get_period_usage_totals(db: Session, sub: Subscription) -> tuple[float, float, float]:
    """Aggregate (total_charged, from_carried_over, from_current_period) for sub's current period."""
    start_bound = _period_bound(db, sub.current_period_start)
    end_bound = _period_bound(db, sub.current_period_end)
    row = db.execute(
        select(
            func.coalesce(func.sum(UsageRecord.minutes_charged), 0.0),
            func.coalesce(func.sum(UsageRecord.from_carried_over), 0.0),
            func.coalesce(func.sum(UsageRecord.from_current_period), 0.0),
        ).where(
            UsageRecord.user_id == sub.user_id,
            UsageRecord.created_at >= start_bound,
            UsageRecord.created_at < end_bound,
        )
    ).one()
    return (
        round(float(row[0] or 0.0), 2),
        round(float(row[1] or 0.0), 2),
        round(float(row[2] or 0.0), 2),
    )


def get_period_usage_records(db: Session, sub: Subscription) -> list[tuple[UsageRecord, str | None]]:
    """Return all UsageRecord rows and project titles within sub's current billing period."""
    start_bound = _period_bound(db, sub.current_period_start)
    end_bound = _period_bound(db, sub.current_period_end)
    return list(
        db.execute(
            select(UsageRecord, Project.title)
            .outerjoin(Project, UsageRecord.project_id == Project.id)
            .where(
                UsageRecord.user_id == sub.user_id,
                UsageRecord.created_at >= start_bound,
                UsageRecord.created_at < end_bound,
            )
            .order_by(UsageRecord.created_at.desc())
        ).all()
    )


def sync_subscription_usage_from_records(
    db: Session,
    sub: Subscription,
    *,
    force_exact: bool = False,
) -> tuple[float, float, float]:
    """
    Reconcile subscription usage counters from aggregated current-period UsageRecord rows.
    Returns (total_used, carried_over_used, current_period_used).
    """
    sum_total, sum_carried, _sum_current = get_period_usage_totals(db, sub)
    carried_used = round(min(max(0.0, sub.carried_over_minutes), sum_carried), 2)
    current_used = round(max(0.0, sum_total - carried_used), 2)
    stored_total = round(sub.carried_over_used_minutes + sub.current_period_used_minutes, 2)

    if force_exact or sum_total > stored_total:
        if (
            sub.carried_over_used_minutes != carried_used
            or sub.current_period_used_minutes != current_used
        ):
            sub.carried_over_used_minutes = carried_used
            sub.current_period_used_minutes = current_used
            db.commit()
            db.refresh(sub)
        return sum_total, carried_used, current_used

    return (
        stored_total,
        round(sub.carried_over_used_minutes, 2),
        round(sub.current_period_used_minutes, 2),
    )


def compute_period_balances(
    allowance: float,
    carried_over: float,
    total_used: float,
    carried_used: float,
) -> tuple[float, float, float]:
    """Return (carried_over_remaining, current_period_remaining, total_remaining)."""
    carried_rem = max(0.0, round(carried_over - carried_used, 2))
    total_budget = round(allowance + carried_over, 2)
    total_rem = max(0.0, round(total_budget - total_used, 2))
    current_rem = max(0.0, round(total_rem - carried_rem, 2))
    return carried_rem, current_rem, total_rem


def get_balances(sub: Subscription) -> tuple[float, float, float]:
    """Return (carried_over_remaining, current_period_remaining, total_remaining)."""
    carried_rem = max(
        0.0,
        round(sub.carried_over_minutes - sub.carried_over_used_minutes, 2),
    )
    current_rem = max(
        0.0,
        round(sub.current_period_allowance_minutes - sub.current_period_used_minutes, 2),
    )
    return carried_rem, current_rem, round(carried_rem + current_rem, 2)


def rollover_if_needed(
    db: Session,
    sub: Subscription,
    user: User,
    now: datetime | None = None,
) -> bool:
    """
    Apply exact single-period rollover across month boundaries:
    - Unused current-period minutes carry over to the next period ONCE.
    - Unused carried-over minutes from the ending period EXPIRE at period end.
    - Free tier has a single fixed allowance (no rollover stacking).
    - Pending cancel_at_period_end downgrades cleanly to Free at period end.
    """
    now_utc = ensure_utc(now or utcnow())
    period_end = ensure_utc(sub.current_period_end)
    changed = False

    while now_utc >= period_end:
        changed = True
        if sub.cancel_at_period_end:
            free_spec = PLANS["free"]
            sub.plan_tier = "free"
            user.plan_tier = "free"
            sub.status = "active"
            sub.cancel_at_period_end = False
            sub.current_period_allowance_minutes = free_spec.monthly_minutes
            sub.current_period_used_minutes = 0.0
            sub.carried_over_minutes = 0.0
            sub.carried_over_used_minutes = 0.0
            db.add(
                BillingEvent(
                    user_id=user.id,
                    event_type="subscription_ended",
                    plan_tier="free",
                    amount_usd_cents=0,
                    amount_pkr=0,
                    description="Cancelled paid plan ended at billing boundary; switched to Free.",
                    is_test_event=False,
                )
            )
        elif get_plan_spec(sub.plan_tier).supports_rollover:
            # Unused current-period minutes roll over ONCE; previous carried-over expires
            unused_current = max(
                0.0,
                round(sub.current_period_allowance_minutes - sub.current_period_used_minutes, 2),
            )
            sub.carried_over_minutes = unused_current
            sub.carried_over_used_minutes = 0.0
            sub.current_period_used_minutes = 0.0
        else:
            # Free tier: one allowance per account (does not stack or refresh free minutes)
            sub.carried_over_minutes = 0.0
            sub.carried_over_used_minutes = 0.0

        sub.current_period_start = period_end
        period_end = advance_one_month(period_end)
        sub.current_period_end = period_end

    if changed:
        db.commit()
        db.refresh(sub)
    return changed


def get_or_create_subscription(
    db: Session,
    user: User,
    now: datetime | None = None,
) -> Subscription:
    sub = db.execute(
        select(Subscription).where(Subscription.user_id == user.id)
    ).scalar_one_or_none()

    now_utc = ensure_utc(now or utcnow())
    if sub is None:
        spec = get_plan_spec(user.plan_tier)
        sub = Subscription(
            user_id=user.id,
            plan_tier=spec.tier,
            status="active",
            current_period_start=now_utc,
            current_period_end=advance_one_month(now_utc),
            current_period_allowance_minutes=spec.monthly_minutes,
            current_period_used_minutes=0.0,
            carried_over_minutes=0.0,
            carried_over_used_minutes=0.0,
            cancel_at_period_end=False,
        )
        db.add(sub)
        db.commit()
        db.refresh(sub)
        return sub

    rollover_if_needed(db, sub, user, now=now_utc)
    return sub


def ensure_sufficient_minutes(
    db: Session,
    user: User,
    required_minutes: float,
    now: datetime | None = None,
) -> Subscription:
    sub = get_or_create_subscription(db, user, now=now)
    sync_subscription_usage_from_records(db, sub, force_exact=False)
    _, _, total_rem = get_balances(sub)
    needed = max(0.1, round(required_minutes, 2))
    if total_rem < needed:
        raise InsufficientMinutesError(
            f"Insufficient processing minutes: need {needed:.1f} min, "
            f"but only {total_rem:.1f} min remaining on your {sub.plan_tier} plan."
        )
    return sub


def consume_minutes(
    sub: Subscription,
    minutes: float,
) -> tuple[float, float]:
    """
    Deduct minutes in exact required order:
    1. Carried-over minutes first
    2. Current-period minutes second
    Returns (from_carried_over, from_current_period).
    """
    to_charge = max(0.0, round(minutes, 2))
    carried_rem = max(
        0.0, round(sub.carried_over_minutes - sub.carried_over_used_minutes, 2)
    )
    from_carried = round(min(carried_rem, to_charge), 2)
    from_current = round(to_charge - from_carried, 2)

    sub.carried_over_used_minutes = round(sub.carried_over_used_minutes + from_carried, 2)
    sub.current_period_used_minutes = round(sub.current_period_used_minutes + from_current, 2)
    return from_carried, from_current
