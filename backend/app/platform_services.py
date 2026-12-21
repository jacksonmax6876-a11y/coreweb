import hashlib
import json
import logging
import re
import unicodedata
from calendar import monthrange
from datetime import datetime, timezone

from sqlalchemy import func
from sqlalchemy.orm import Session

from .config import settings
from .models import (
    Agent,
    AgentNotification,
    ClientPropertyRequest,
    Property,
    PropertyMatch,
    PushSubscription,
    Referral,
    ReferralReward,
    Subscription,
    User,
    utcnow,
)

logger = logging.getLogger(__name__)


def normalized(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    return re.sub(r"\s+", " ", value).strip()


def property_fingerprint(values: dict) -> str:
    identity = {
        "title": normalized(values["title"]),
        "category": values["category"],
        "type": normalized(values["property_type"]),
        "state": normalized(values["state"]),
        "city": normalized(values["city"]),
        "area": normalized(values.get("area", "")),
        "price": f'{float(values["price"]):.2f}',
    }
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()


def approved_property_count(db: Session, agent_id: int) -> int:
    return int(
        db.query(func.count(func.distinct(Property.listing_fingerprint)))
        .filter(
            Property.owner_agent_id == agent_id,
            Property.status == "active",
            Property.listing_fingerprint.is_not(None),
        )
        .scalar()
        or 0
    )


def add_month(value: datetime) -> datetime:
    month = value.month % 12 + 1
    year = value.year + (1 if value.month == 12 else 0)
    return value.replace(year=year, month=month, day=min(value.day, monthrange(year, month)[1]))


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def grant_subscription_month(db: Session, agent_id: int, plan: str, source: str) -> Subscription:
    now = utcnow()
    latest = (
        db.query(Subscription)
        .filter(Subscription.agent_id == agent_id, Subscription.status == "active")
        .order_by(Subscription.expires_at.desc())
        .first()
    )
    latest_expiry = as_utc(latest.expires_at) if latest else now
    starts_at = latest_expiry if latest and latest_expiry > now else now
    subscription = Subscription(
        agent_id=agent_id,
        plan=plan,
        source=source,
        status="active",
        starts_at=starts_at,
        expires_at=add_month(starts_at),
    )
    db.add(subscription)
    db.flush()
    return subscription


def active_subscription(db: Session, agent_id: int) -> Subscription | None:
    now = utcnow()
    return (
        db.query(Subscription)
        .filter(
            Subscription.agent_id == agent_id,
            Subscription.status == "active",
            Subscription.starts_at <= now,
            Subscription.expires_at > now,
        )
        .order_by(Subscription.expires_at.desc())
        .first()
    )


def notify_agent(db: Session, agent_id: int, match: PropertyMatch, message: str) -> None:
    agent = db.get(Agent, agent_id)
    if not agent:
        return
    notification = AgentNotification(user_id=agent.user_id, match_id=match.id, message=message)
    db.add(notification)
    db.flush()
    push_to_agent(db, agent_id, {"title": "New property match", "body": message, "url": "/agent/dashboard"})


def push_to_agent(db: Session, agent_id: int, payload: dict) -> None:
    if not settings.vapid_public_key or not settings.vapid_private_key:
        return
    subscriptions = db.query(PushSubscription).filter(PushSubscription.agent_id == agent_id).all()
    if not subscriptions:
        return
    try:
        from pywebpush import WebPushException, webpush
    except ImportError:
        logger.error("Push delivery is configured but pywebpush is not installed")
        return
    for subscription in subscriptions:
        try:
            webpush(
                subscription_info={
                    "endpoint": subscription.endpoint,
                    "keys": {"p256dh": subscription.p256dh, "auth": subscription.auth},
                },
                data=json.dumps(payload),
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_subject},
            )
        except WebPushException as exc:
            response = getattr(exc, "response", None)
            if response is not None and response.status_code in (404, 410):
                db.delete(subscription)
            else:
                logger.warning("Push notification delivery failed: %s", exc)


def _new_match(db: Session, request: ClientPropertyRequest, prop: Property) -> bool:
    if not prop.owner_agent_id or prop.owner_agent_id == request.agent_id:
        return False
    existing = (
        db.query(PropertyMatch.id)
        .filter(PropertyMatch.request_id == request.id, PropertyMatch.property_id == prop.id)
        .first()
    )
    if existing:
        return False
    match = PropertyMatch(
        request_id=request.id,
        property_id=prop.id,
        seeker_agent_id=request.agent_id,
        listing_agent_id=prop.owner_agent_id,
        score=100,
    )
    db.add(match)
    db.flush()
    notify_agent(
        db,
        request.agent_id,
        match,
        f"A property from another agent matches client request #{request.id}.",
    )
    notify_agent(
        db,
        prop.owner_agent_id,
        match,
        f"Your listing “{prop.title}” matches another agent’s client request.",
    )
    return True


def match_request(db: Session, request: ClientPropertyRequest) -> int:
    query = db.query(Property).filter(
        Property.status == "active",
        Property.owner_agent_id.is_not(None),
        Property.owner_agent_id != request.agent_id,
        Property.category == request.category,
        Property.state.ilike(f"%{request.state}%"),
        Property.city.ilike(f"%{request.city}%"),
        Property.price <= request.max_price,
    )
    if request.min_price is not None:
        query = query.filter(Property.price >= request.min_price)
    if request.property_type:
        query = query.filter(Property.property_type.ilike(f"%{request.property_type}%"))
    if request.min_bedrooms:
        query = query.filter(Property.bedrooms >= request.min_bedrooms)
    return sum(_new_match(db, request, prop) for prop in query.limit(500).all())


def match_approved_property(db: Session, prop: Property) -> int:
    if prop.status != "active" or not prop.owner_agent_id:
        return 0
    query = db.query(ClientPropertyRequest).filter(
        ClientPropertyRequest.status == "open",
        ClientPropertyRequest.agent_id != prop.owner_agent_id,
        ClientPropertyRequest.category == prop.category,
        ClientPropertyRequest.state.ilike(f"%{prop.state}%"),
        ClientPropertyRequest.city.ilike(f"%{prop.city}%"),
        ClientPropertyRequest.max_price >= prop.price,
    )
    if prop.property_type:
        query = query.filter(
            (ClientPropertyRequest.property_type.is_(None))
            | ClientPropertyRequest.property_type.ilike(f"%{prop.property_type}%")
        )
    return sum(_new_match(db, request, prop) for request in query.limit(1000).all())


def evaluate_referral_rewards(db: Session, referred_agent_id: int) -> None:
    referral = (
        db.query(Referral)
        .filter(Referral.referred_agent_id == referred_agent_id, Referral.status == "pending")
        .first()
    )
    if not referral or approved_property_count(db, referred_agent_id) < 5:
        return
    referral.status = "successful"
    referral.qualified_at = utcnow()
    db.flush()

    successful_count = (
        db.query(func.count(Referral.id))
        .filter(
            Referral.referrer_agent_id == referral.referrer_agent_id,
            Referral.status == "successful",
        )
        .scalar()
        or 0
    )
    milestones = ((5, "pro"), (10, "premium"))
    for milestone, plan in milestones:
        if successful_count >= milestone and not (
            db.query(ReferralReward.id)
            .filter(
                ReferralReward.agent_id == referral.referrer_agent_id,
                ReferralReward.milestone == milestone,
            )
            .first()
        ):
            subscription = grant_subscription_month(db, referral.referrer_agent_id, plan, "referral")
            db.add(
                ReferralReward(
                    agent_id=referral.referrer_agent_id,
                    milestone=milestone,
                    plan=plan,
                    subscription_id=subscription.id,
                )
            )
