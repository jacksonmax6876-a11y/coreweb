import logging
import mimetypes
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, aliased

from .auth import require_admin, require_agent
from .config import settings
from .database import get_db
from .models import (
    Agent,
    AgentNotification,
    ClientPropertyRequest,
    CollaborationRequest,
    CommissionAgreement,
    Enquiry,
    PaymentSubmission,
    PlatformSetting,
    Property,
    PropertyConnection,
    PropertyMatch,
    PushSubscription,
    Referral,
    ReferralReward,
    Subscription,
    User,
    utcnow,
)
from .platform_services import (
    active_subscription,
    approved_property_count,
    grant_subscription_month,
    match_request,
)
from .storage import (
    PRIVATE_RECEIPT_BUCKET,
    StorageError,
    StorageObjectNotFound,
    delete_object,
    download_object,
    upload_object,
)
from .schemas import (
    ClientPropertyRequestIn,
    ClientRequestStatus,
    CollaborationDecision,
    CollaborationIn,
    FeaturedUpdate,
    PaymentReviewIn,
    PlatformSettingUpdate,
    PushSubscriptionIn,
    SubscriptionAdminUpdate,
    WhatsAppUpdate,
    AgentVerificationUpdate,
    AgentSearchAccessUpdate,
    CollaborationPreferenceUpdate,
)

router = APIRouter(prefix="/api")
RECEIPT_DIR = settings.private_receipt_dir
RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
PLAN_PRICES = {"pro": 5000, "premium": 10000}
_logger = logging.getLogger(__name__)


def _receipt_response(filename: str):
    if settings.supabase_storage_enabled:
        try:
            content = download_object(PRIVATE_RECEIPT_BUCKET, filename)
        except StorageObjectNotFound as exc:
            raise HTTPException(404, "The uploaded receipt file is no longer available") from exc
        except StorageError as exc:
            raise HTTPException(502, "Private receipt storage is unavailable. Please try again.") from exc
        return Response(
            content,
            media_type=mimetypes.guess_type(filename)[0] or "application/octet-stream",
            headers={"Cache-Control": "private, no-store"},
        )

    path = RECEIPT_DIR / filename
    if not path.is_file():
        raise HTTPException(404, "The uploaded receipt file is no longer available")
    return FileResponse(path)


def _profile(db: Session, user: User) -> Agent:
    profile = db.query(Agent).filter(Agent.user_id == user.id).first()
    if not profile:
        raise HTTPException(409, "Complete your agent profile before continuing")
    return profile


def _search_access_enabled(profile: Agent, approved: int) -> bool:
    return bool(profile.phone and (approved >= 5 or profile.search_access_override))


def _require_search_access(db: Session, user: User) -> Agent:
    profile = _profile(db, user)
    if not profile.phone:
        raise HTTPException(409, "Add your WhatsApp number before searching for client properties")
    approved = approved_property_count(db, profile.id)
    if approved < 5 and not profile.search_access_override:
        raise HTTPException(
            403,
            f"Property search unlocks after 5 distinct listings are approved. You have {approved}.",
        )
    return profile


def _active_connections_count(db: Session, agent_id: int) -> int:
    return int(
        db.query(func.count(PropertyConnection.id))
        .filter(
            PropertyConnection.status == "successful",
            or_(
                PropertyConnection.agent_a_id == agent_id,
                PropertyConnection.agent_b_id == agent_id,
            ),
        )
        .scalar()
        or 0
    )


def _expire_subscriptions(db: Session) -> None:
    now = utcnow()
    db.query(Subscription).filter(
        Subscription.status == "active",
        Subscription.expires_at <= now,
    ).update({"status": "expired"}, synchronize_session=False)
    db.flush()


def _property_card(prop: Property) -> dict:
    return {
        "id": prop.id,
        "title": prop.title,
        "category": prop.category,
        "property_type": prop.property_type,
        "price": float(prop.price),
        "state": prop.state,
        "city": prop.city,
        "area": prop.area,
        "bedrooms": prop.bedrooms,
        "image_url": prop.image_url,
        "featured": prop.featured,
    }


@router.get("/plans")
def plans():
    return [
        {
            "plan": "pro",
            "name": "Pro",
            "price": PLAN_PRICES["pro"],
            "duration": "1 calendar month",
            "features": ["Agent property search", "Automatic matches", "Collaboration requests"],
        },
        {
            "plan": "premium",
            "name": "Premium",
            "price": PLAN_PRICES["premium"],
            "duration": "1 calendar month",
            "features": [
                "All Pro features",
                "Up to 3 featured, approved properties",
            ],
        },
    ]


@router.get("/public/agents/{agent_id}")
def public_agent_profile(
    agent_id: int,
    db: Session = Depends(get_db),
):
    profile = db.query(Agent).filter(Agent.id == agent_id).first()
    if not profile or profile.verification_status == "suspended":
        raise HTTPException(404, "Agent profile not found")
    user = db.get(User, profile.user_id)
    if not user or user.role != "agent":
        raise HTTPException(404, "Agent profile not found")
    properties = (
        db.query(Property)
        .filter(Property.owner_agent_id == profile.id, Property.status == "active")
        .order_by(Property.featured.desc(), Property.created_at.desc())
        .all()
    )
    return {
        "id": profile.id,
        "full_name": user.full_name,
        "agency_name": profile.agency_name,
        "whatsapp_phone": profile.phone,
        "verification_status": profile.verification_status,
        "properties": [
            {
                "id": prop.id,
                "title": prop.title,
                "description": prop.description,
                "category": prop.category,
                "property_type": prop.property_type,
                "price": float(prop.price),
                "currency": prop.currency,
                "state": prop.state,
                "city": prop.city,
                "area": prop.area,
                "bedrooms": prop.bedrooms,
                "bathrooms": prop.bathrooms,
                "image_url": prop.image_url,
                "featured": prop.featured,
            }
            for prop in properties
        ],
    }


@router.get("/agent/subscriptions")
def agent_subscription_history(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    _expire_subscriptions(db)
    db.commit()
    return [
        {
            "id": item.id,
            "plan": item.plan,
            "source": item.source,
            "status": item.status,
            "starts_at": item.starts_at,
            "expires_at": item.expires_at,
        }
        for item in db.query(Subscription)
        .filter(Subscription.agent_id == profile.id)
        .order_by(Subscription.created_at.desc())
        .all()
    ]


@router.get("/agent/profile")
def agent_profile(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    return {
        "id": profile.id,
        "full_name": user.full_name,
        "email": user.email,
        "whatsapp_phone": profile.phone,
        "agency_name": profile.agency_name,
        "verification_status": profile.verification_status,
        "referral_code": profile.referral_code,
        "setup_complete": bool(profile.phone),
        "collaboration_enabled": profile.collaboration_enabled,
    }


@router.put("/agent/profile/whatsapp")
def update_whatsapp(
    payload: WhatsAppUpdate,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    profile.phone = payload.whatsapp_phone
    if profile.verification_status == "onboarding_pending":
        profile.verification_status = "unverified"
    db.commit()
    return {"whatsapp_phone": profile.phone, "setup_complete": True}


@router.patch("/agent/profile/collaboration")
def update_collaboration_preference(
    payload: CollaborationPreferenceUpdate,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    profile.collaboration_enabled = payload.enabled
    db.commit()
    return {"collaboration_enabled": profile.collaboration_enabled}


@router.get("/agent/dashboard")
def agent_dashboard(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    _expire_subscriptions(db)
    db.commit()
    subscription = active_subscription(db, profile.id)
    approved = approved_property_count(db, profile.id)
    referral_count = (
        db.query(func.count(Referral.id))
        .filter(Referral.referrer_agent_id == profile.id, Referral.status == "successful")
        .scalar()
        or 0
    )
    unread = (
        db.query(func.count(AgentNotification.id))
        .filter(AgentNotification.user_id == user.id, AgentNotification.read_at.is_(None))
        .scalar()
        or 0
    )
    return {
        "agent": {
            "id": profile.id,
            "full_name": user.full_name,
            "email": user.email,
            "whatsapp_phone": profile.phone,
            "agency_name": profile.agency_name,
            "verification_status": profile.verification_status,
            "referral_code": profile.referral_code,
            "collaboration_enabled": profile.collaboration_enabled,
        },
        "approved_properties": approved,
        "properties_to_unlock_search": max(0, 5 - approved),
        "search_access_override": profile.search_access_override,
        "search_unlocked": _search_access_enabled(profile, approved),
        "total_properties": db.query(func.count(Property.id))
        .filter(Property.owner_agent_id == profile.id)
        .scalar()
        or 0,
        "successful_referrals": referral_count,
        "referral_rewards": [
            {"milestone": row.milestone, "plan": row.plan, "created_at": row.created_at}
            for row in db.query(ReferralReward)
            .filter(ReferralReward.agent_id == profile.id)
            .order_by(ReferralReward.milestone)
            .all()
        ],
        "successful_connections": _active_connections_count(db, profile.id),
        "free_connections_remaining": int(_active_connections_count(db, profile.id) == 0),
        "active_subscription": (
            {
                "plan": subscription.plan,
                "expires_at": subscription.expires_at,
                "source": subscription.source,
            }
            if subscription
            else None
        ),
        "unread_notifications": unread,
    }


@router.get("/agent/requests")
def list_client_requests(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    requests = (
        db.query(ClientPropertyRequest)
        .filter(ClientPropertyRequest.agent_id == profile.id)
        .order_by(ClientPropertyRequest.created_at.desc())
        .all()
    )
    result = []
    for item in requests:
        matched_properties = (
            db.query(Property)
            .join(PropertyMatch, PropertyMatch.property_id == Property.id)
            .filter(PropertyMatch.request_id == item.id)
            .order_by(PropertyMatch.created_at.desc())
            .all()
        )
        result.append(
            {
                "id": item.id,
                "client_reference": item.client_reference,
                "category": item.category,
                "property_type": item.property_type,
                "state": item.state,
                "city": item.city,
                "min_price": float(item.min_price) if item.min_price is not None else None,
                "max_price": float(item.max_price),
                "min_bedrooms": item.min_bedrooms,
                "notes": item.notes,
                "status": item.status,
                "created_at": item.created_at,
                "matches": [_property_card(prop) for prop in matched_properties],
            }
        )
    return result


@router.get("/agent/properties")
def agent_properties(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    return [
        {
            **_property_card(prop),
            "status": prop.status,
            "source_name": prop.source_name,
        }
        for prop in db.query(Property)
        .filter(Property.owner_agent_id == profile.id)
        .order_by(Property.created_at.desc())
        .limit(200)
        .all()
    ]


@router.post("/agent/requests", status_code=201)
def create_client_request(
    payload: ClientPropertyRequestIn,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _require_search_access(db, user)
    request_record = ClientPropertyRequest(
        agent_id=profile.id,
        **payload.model_dump(),
    )
    request_record.state = request_record.state.strip()
    request_record.city = request_record.city.strip()
    request_record.client_reference = request_record.client_reference.strip()
    db.add(request_record)
    db.flush()
    matches_created = match_request(db, request_record)
    db.commit()
    db.refresh(request_record)
    return {"id": request_record.id, "status": request_record.status, "new_matches": matches_created}


@router.patch("/agent/requests/{request_id}/status")
def update_client_request(
    request_id: int,
    payload: ClientRequestStatus,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    request_record = (
        db.query(ClientPropertyRequest)
        .filter(ClientPropertyRequest.id == request_id, ClientPropertyRequest.agent_id == profile.id)
        .first()
    )
    if not request_record:
        raise HTTPException(404, "Client property request not found")
    request_record.status = payload.status
    db.commit()
    return {"id": request_record.id, "status": request_record.status}


@router.get("/agent/property-search")
def search_client_properties(
    category: str | None = Query(default=None, pattern="^(sale|rent)$"),
    state: str | None = None,
    city: str | None = None,
    property_type: str | None = None,
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    bedrooms: int | None = Query(default=None, ge=0),
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _require_search_access(db, user)
    query = db.query(Property).filter(
        Property.status == "active",
        Property.owner_agent_id != profile.id,
    )
    if category:
        query = query.filter(Property.category == category)
    if state:
        query = query.filter(Property.state.ilike(f"%{state.strip()}%"))
    if city:
        query = query.filter(Property.city.ilike(f"%{city.strip()}%"))
    if property_type:
        query = query.filter(Property.property_type.ilike(f"%{property_type.strip()}%"))
    if min_price is not None:
        query = query.filter(Property.price >= min_price)
    if max_price is not None:
        query = query.filter(Property.price <= max_price)
    if bedrooms is not None:
        query = query.filter(Property.bedrooms >= bedrooms)
    return [_property_card(item) for item in query.order_by(Property.featured.desc(), Property.created_at.desc()).limit(100).all()]


@router.get("/agent/matches")
def list_matches(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    rows = (
        db.query(PropertyMatch, Property, ClientPropertyRequest)
        .join(Property, Property.id == PropertyMatch.property_id)
        .join(ClientPropertyRequest, ClientPropertyRequest.id == PropertyMatch.request_id)
        .filter(or_(PropertyMatch.seeker_agent_id == profile.id, PropertyMatch.listing_agent_id == profile.id))
        .order_by(PropertyMatch.created_at.desc())
        .limit(200)
        .all()
    )
    result = []
    for match, prop, request in rows:
        other_agent_id = (
            match.listing_agent_id
            if match.seeker_agent_id == profile.id
            else match.seeker_agent_id
        )
        other_agent = db.get(Agent, other_agent_id)
        result.append({
            "id": match.id,
            "status": match.status,
            "role": "seeking" if match.seeker_agent_id == profile.id else "listing",
            "created_at": match.created_at,
            "request": {
                "id": request.id,
                "client_reference": request.client_reference if match.seeker_agent_id == profile.id else None,
                "category": request.category,
                "state": request.state,
                "city": request.city,
                "max_price": float(request.max_price),
            },
            "property": {
                **_property_card(prop),
                "collaboration_available": bool(other_agent and other_agent.collaboration_enabled),
            },
        })
    return result


@router.get("/agent/notifications")
def agent_notifications(
    unread_only: bool = False,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    query = db.query(AgentNotification).filter(AgentNotification.user_id == user.id)
    if unread_only:
        query = query.filter(AgentNotification.read_at.is_(None))
    return [
        {
            "id": item.id,
            "match_id": item.match_id,
            "message": item.message,
            "read": item.read_at is not None,
            "created_at": item.created_at,
        }
        for item in query.order_by(AgentNotification.created_at.desc()).limit(100).all()
    ]


@router.post("/agent/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    notification = (
        db.query(AgentNotification)
        .filter(AgentNotification.id == notification_id, AgentNotification.user_id == user.id)
        .first()
    )
    if not notification:
        raise HTTPException(404, "Notification not found")
    notification.read_at = utcnow()
    db.commit()
    return {"id": notification.id, "read": True}


@router.get("/pwa/public-key")
def pwa_public_key():
    return {"public_key": settings.vapid_public_key}


@router.post("/agent/push-subscriptions", status_code=201)
def save_push_subscription(
    payload: PushSubscriptionIn,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    p256dh = payload.keys.get("p256dh")
    auth_key = payload.keys.get("auth")
    if not p256dh or not auth_key:
        raise HTTPException(422, "A valid browser push subscription is required")
    endpoint = str(payload.endpoint)
    row = db.query(PushSubscription).filter(PushSubscription.endpoint == endpoint).first()
    if row:
        row.agent_id = profile.id
        row.p256dh = p256dh
        row.auth = auth_key
    else:
        db.add(PushSubscription(agent_id=profile.id, endpoint=endpoint, p256dh=p256dh, auth=auth_key))
    db.commit()
    return {"saved": True}


@router.get("/agent/collaborations")
def agent_collaborations(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    rows = (
        db.query(CollaborationRequest)
        .filter(
            or_(
                CollaborationRequest.requester_agent_id == profile.id,
                CollaborationRequest.recipient_agent_id == profile.id,
            )
        )
        .order_by(CollaborationRequest.created_at.desc())
        .limit(200)
        .all()
    )
    result = []
    for row in rows:
        agreement = db.query(CommissionAgreement).filter(CommissionAgreement.collaboration_id == row.id).first()
        match = db.get(PropertyMatch, row.match_id)
        prop = db.get(Property, match.property_id) if match else None
        other_id = row.recipient_agent_id if profile.id == row.requester_agent_id else row.requester_agent_id
        other = db.get(Agent, other_id)
        other_user = db.get(User, other.user_id) if other else None
        connection = db.query(PropertyConnection).filter(PropertyConnection.match_id == row.match_id).first()
        result.append(
            {
                "id": row.id,
                "status": row.status,
                "incoming": row.recipient_agent_id == profile.id,
                "other_agent": other_user.full_name if other_user else "Agent",
                "message": row.message,
                "created_at": row.created_at,
                "property": _property_card(prop) if prop else None,
                "connection": (
                    {
                        "id": connection.id,
                        "status": connection.status,
                        "agent_confirmed": (
                            connection.agent_a_confirmed
                            if connection.agent_a_id == profile.id
                            else connection.agent_b_confirmed
                        ),
                    }
                    if connection
                    else None
                ),
                "agreement": (
                    {
                        "commission_type": agreement.commission_type,
                        "commission_value": float(agreement.commission_value),
                        "terms": agreement.terms,
                        "status": agreement.status,
                        "both_accepted": agreement.proposer_accepted and agreement.recipient_accepted,
                    }
                    if agreement
                    else None
                ),
            }
        )
    return result


@router.post("/agent/collaborations", status_code=201)
def request_collaboration(
    payload: CollaborationIn,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _require_search_access(db, user)
    if not profile.collaboration_enabled:
        raise HTTPException(409, "Enable collaboration in your profile settings before sending requests")
    match = db.get(PropertyMatch, payload.match_id)
    if not match or profile.id not in (match.seeker_agent_id, match.listing_agent_id):
        raise HTTPException(404, "Property match not found")
    if match.status != "new":
        raise HTTPException(409, "This property match already has a collaboration request")
    requester_id = profile.id
    recipient_id = match.listing_agent_id if profile.id == match.seeker_agent_id else match.seeker_agent_id
    recipient = db.get(Agent, recipient_id)
    if not recipient or not recipient.collaboration_enabled:
        raise HTTPException(409, "This agent is not accepting collaboration requests")
    collaboration = CollaborationRequest(
        match_id=match.id,
        requester_agent_id=requester_id,
        recipient_agent_id=recipient_id,
        message=payload.terms,
    )
    db.add(collaboration)
    db.flush()
    db.add(
        CommissionAgreement(
            collaboration_id=collaboration.id,
            proposer_agent_id=profile.id,
            commission_type=payload.commission_type,
            commission_value=payload.commission_value,
            terms=payload.terms,
            proposer_accepted=True,
        )
    )
    match.status = "collaboration_requested"
    db.commit()
    return {"id": collaboration.id, "status": collaboration.status, "agreement_status": "pending"}


@router.post("/agent/collaborations/{collaboration_id}/respond")
def respond_collaboration(
    collaboration_id: int,
    payload: CollaborationDecision,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    collaboration = db.get(CollaborationRequest, collaboration_id)
    if not collaboration or collaboration.recipient_agent_id != profile.id:
        raise HTTPException(404, "Incoming collaboration request not found")
    if collaboration.status != "pending":
        raise HTTPException(409, "This collaboration request has already been answered")
    if payload.accept and not profile.collaboration_enabled:
        raise HTTPException(409, "Enable collaboration in your profile settings before accepting requests")
    agreement = (
        db.query(CommissionAgreement)
        .filter(CommissionAgreement.collaboration_id == collaboration.id)
        .first()
    )
    collaboration.status = "accepted" if payload.accept else "declined"
    collaboration.message = payload.message or collaboration.message
    if agreement:
        agreement.recipient_accepted = payload.accept
        agreement.status = "agreed" if payload.accept else "declined"
        agreement.agreed_at = utcnow() if payload.accept else None
    match = db.get(PropertyMatch, collaboration.match_id)
    if payload.accept and match:
        db.add(
            PropertyConnection(
                match_id=match.id,
                agent_a_id=collaboration.requester_agent_id,
                agent_b_id=collaboration.recipient_agent_id,
            )
        )
    elif match:
        match.status = "declined"
    db.commit()
    return {"id": collaboration.id, "status": collaboration.status}


@router.post("/agent/connections/{connection_id}/confirm")
def confirm_connection(
    connection_id: int,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    connection = db.get(PropertyConnection, connection_id)
    if not connection or profile.id not in (connection.agent_a_id, connection.agent_b_id):
        raise HTTPException(404, "Property connection not found")
    if connection.status == "successful":
        return {"id": connection.id, "status": "successful"}
    if profile.id == connection.agent_a_id:
        connection.agent_a_confirmed = True
    else:
        connection.agent_b_confirmed = True
    if connection.agent_a_confirmed and connection.agent_b_confirmed:
        for agent_id in (connection.agent_a_id, connection.agent_b_id):
            if _active_connections_count(db, agent_id) == 0:
                continue
            if not active_subscription(db, agent_id):
                raise HTTPException(402, "Your free successful connection has been used. Subscribe to continue.")
        connection.status = "successful"
        connection.successful_at = utcnow()
        match = db.get(PropertyMatch, connection.match_id)
        if match:
            match.status = "connected"
    db.commit()
    return {"id": connection.id, "status": connection.status}


@router.get("/agent/referrals")
def agent_referrals(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    records = (
        db.query(Referral, User)
        .join(Agent, Agent.id == Referral.referred_agent_id)
        .join(User, User.id == Agent.user_id)
        .filter(Referral.referrer_agent_id == profile.id)
        .order_by(Referral.created_at.desc())
        .all()
    )
    successes = sum(referral.status == "successful" for referral, _ in records)
    next_reward = "pro" if successes < 5 else "premium" if successes < 10 else None
    next_milestone = 5 if successes < 5 else 10 if successes < 10 else None
    return {
        "referral_code": profile.referral_code,
        "successful_count": successes,
        "next_reward": next_reward,
        "next_milestone": next_milestone,
        "referrals": [
            {
                "agent_name": referred.full_name,
                "status": referral.status,
                "created_at": referral.created_at,
                "qualified_at": referral.qualified_at,
            }
            for referral, referred in records
        ],
        "rewards": [
            {"milestone": reward.milestone, "plan": reward.plan, "created_at": reward.created_at}
            for reward in db.query(ReferralReward)
            .filter(ReferralReward.agent_id == profile.id)
            .order_by(ReferralReward.milestone)
            .all()
        ],
    }


@router.post("/agent/properties/{property_id}/featured")
def set_featured_property(
    property_id: int,
    payload: FeaturedUpdate,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    prop = (
        db.query(Property)
        .filter(Property.id == property_id, Property.owner_agent_id == profile.id)
        .first()
    )
    if not prop:
        raise HTTPException(404, "Your property listing was not found")
    if payload.featured:
        subscription = active_subscription(db, profile.id)
        if not subscription or subscription.plan != "premium":
            raise HTTPException(403, "An active Premium subscription is required to feature properties")
        if prop.status != "active":
            raise HTTPException(409, "Only administrator-approved properties can be featured")
        featured_count = (
            db.query(func.count(Property.id))
            .filter(Property.owner_agent_id == profile.id, Property.featured.is_(True), Property.status == "active")
            .scalar()
            or 0
        )
        if not prop.featured and featured_count >= 3:
            raise HTTPException(409, "Premium includes up to 3 featured properties at a time")
    prop.featured = payload.featured
    db.commit()
    return {"id": prop.id, "featured": prop.featured}


@router.post("/agent/payments", status_code=201)
async def submit_payment(
    plan: str = Form(...),
    payment_reference: str = Form(..., min_length=3, max_length=120),
    receipt: UploadFile = File(...),
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    if plan not in PLAN_PRICES:
        raise HTTPException(422, "Choose Pro or Premium")
    pending = db.query(PaymentSubmission.id).filter(
        PaymentSubmission.agent_id == profile.id,
        PaymentSubmission.status == "pending",
    ).first()
    if pending:
        raise HTTPException(409, "You already have a payment awaiting administrator review")
    types = {
        "image/jpeg": (".jpg", lambda data: data.startswith(b"\xff\xd8\xff")),
        "image/png": (".png", lambda data: data.startswith(b"\x89PNG\r\n\x1a\n")),
        "image/webp": (".webp", lambda data: data[:4] == b"RIFF" and data[8:12] == b"WEBP"),
        "application/pdf": (".pdf", lambda data: data.startswith(b"%PDF-")),
    }
    accepted = types.get(receipt.content_type or "")
    if not accepted:
        raise HTTPException(415, "Upload a PalmPay transfer receipt as JPG, PNG, WEBP or PDF")
    content = await receipt.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Receipt must be 5 MB or smaller")
    suffix, is_valid = accepted
    if not is_valid(content):
        raise HTTPException(415, "The receipt file does not match its file type")
    filename = f"{uuid4().hex}{suffix}"
    if settings.supabase_storage_enabled:
        try:
            await upload_object(
                PRIVATE_RECEIPT_BUCKET,
                filename,
                content,
                receipt.content_type or "application/octet-stream",
            )
        except StorageError as exc:
            raise HTTPException(502, "Private receipt storage is unavailable. Please try again.") from exc
    else:
        (RECEIPT_DIR / filename).write_bytes(content)
    submission = PaymentSubmission(
        agent_id=profile.id,
        plan=plan,
        amount=PLAN_PRICES[plan],
        payment_reference=payment_reference.strip(),
        receipt_filename=filename,
    )
    try:
        db.add(submission)
        db.commit()
    except Exception:
        db.rollback()
        if settings.supabase_storage_enabled:
            try:
                delete_object(PRIVATE_RECEIPT_BUCKET, filename)
            except StorageError as cleanup_error:
                _logger.error("Could not remove an unreferenced payment receipt: %s", cleanup_error)
        else:
            (RECEIPT_DIR / filename).unlink(missing_ok=True)
        raise
    db.refresh(submission)
    return {"id": submission.id, "status": submission.status, "amount": PLAN_PRICES[plan]}


@router.get("/agent/payments")
def agent_payment_history(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    return [
        {
            "id": payment.id,
            "plan": payment.plan,
            "amount": float(payment.amount),
            "payment_reference": payment.payment_reference,
            "status": payment.status,
            "admin_note": payment.admin_note,
            "created_at": payment.created_at,
            "reviewed_at": payment.reviewed_at,
        }
        for payment in db.query(PaymentSubmission)
        .filter(PaymentSubmission.agent_id == profile.id)
        .order_by(PaymentSubmission.created_at.desc())
        .all()
    ]


@router.get("/agent/payment-instructions")
def payment_instructions(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    setting = db.get(PlatformSetting, "payment_instructions")
    return {"instructions": setting.value if setting else ""}


@router.get("/agent/payments/{payment_id}/receipt")
def get_agent_receipt(
    payment_id: int,
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
):
    profile = _profile(db, user)
    payment = db.get(PaymentSubmission, payment_id)
    if not payment or payment.agent_id != profile.id:
        raise HTTPException(404, "Receipt not found")
    return _receipt_response(payment.receipt_filename)


@router.get("/admin/agents")
def admin_agents(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(User, Agent)
        .join(Agent, Agent.user_id == User.id)
        .order_by(User.created_at.desc())
        .all()
    )
    result = []
    for agent_user, profile in rows:
        approved = approved_property_count(db, profile.id)
        result.append({
            "id": profile.id,
            "user_id": agent_user.id,
            "full_name": agent_user.full_name,
            "email": agent_user.email,
            "phone": profile.phone,
            "agency_name": profile.agency_name,
            "verification_status": profile.verification_status,
            "approved_properties": approved,
            "search_access_override": profile.search_access_override,
            "search_unlocked": _search_access_enabled(profile, approved),
            "referral_code": profile.referral_code,
            "joined_at": agent_user.created_at,
        })
    return result


@router.patch("/admin/agents/{agent_id}/verification")
def update_agent_verification(
    agent_id: int,
    payload: AgentVerificationUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    profile = db.get(Agent, agent_id)
    if not profile:
        raise HTTPException(404, "Agent not found")
    profile.verification_status = payload.verification_status
    db.commit()
    return {"id": profile.id, "verification_status": profile.verification_status}


@router.patch("/admin/agents/{agent_id}/search-access")
def update_agent_search_access(
    agent_id: int,
    payload: AgentSearchAccessUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    profile = db.get(Agent, agent_id)
    if not profile:
        raise HTTPException(404, "Agent not found")
    profile.search_access_override = payload.enabled
    db.commit()
    approved = approved_property_count(db, profile.id)
    return {
        "id": profile.id,
        "search_access_override": profile.search_access_override,
        "search_unlocked": _search_access_enabled(profile, approved),
    }


@router.get("/admin/payments")
def admin_payments(
    status: str | None = Query(default=None, pattern="^(pending|approved|rejected)$"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    query = db.query(PaymentSubmission, Agent, User).join(
        Agent, Agent.id == PaymentSubmission.agent_id
    ).join(User, User.id == Agent.user_id)
    if status:
        query = query.filter(PaymentSubmission.status == status)
    return [
        {
            "id": payment.id,
            "agent_id": profile.id,
            "agent_name": agent_user.full_name,
            "email": agent_user.email,
            "plan": payment.plan,
            "amount": float(payment.amount),
            "payment_reference": payment.payment_reference,
            "status": payment.status,
            "admin_note": payment.admin_note,
            "created_at": payment.created_at,
            "reviewed_at": payment.reviewed_at,
        }
        for payment, profile, agent_user in query.order_by(PaymentSubmission.created_at.desc()).limit(500).all()
    ]


@router.get("/admin/payments/{payment_id}/receipt")
def admin_payment_receipt(
    payment_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    payment = db.get(PaymentSubmission, payment_id)
    if not payment:
        raise HTTPException(404, "Payment submission not found")
    return _receipt_response(payment.receipt_filename)


@router.post("/admin/payments/{payment_id}/review")
def review_payment(
    payment_id: int,
    payload: PaymentReviewIn,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    payment = db.get(PaymentSubmission, payment_id)
    if not payment:
        raise HTTPException(404, "Payment submission not found")
    if payment.status != "pending":
        raise HTTPException(409, "This payment submission has already been reviewed")
    payment.status = "approved" if payload.approved else "rejected"
    payment.admin_note = payload.admin_note.strip()
    payment.reviewed_by_user_id = admin.id
    payment.reviewed_at = utcnow()
    if payload.approved:
        subscription = grant_subscription_month(db, payment.agent_id, payment.plan, "payment")
        payment.subscription_id = subscription.id
    db.commit()
    return {
        "id": payment.id,
        "status": payment.status,
        "subscription_id": payment.subscription_id,
    }


@router.get("/admin/subscriptions")
def admin_subscriptions(
    status: str | None = Query(default=None, pattern="^(active|expired|cancelled)$"),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _expire_subscriptions(db)
    query = db.query(Subscription, Agent, User).join(
        Agent, Agent.id == Subscription.agent_id
    ).join(User, User.id == Agent.user_id)
    if status:
        query = query.filter(Subscription.status == status)
    rows = query.order_by(Subscription.created_at.desc()).limit(500).all()
    db.commit()
    return [
        {
            "id": item.id,
            "agent_id": profile.id,
            "agent_name": agent_user.full_name,
            "plan": item.plan,
            "source": item.source,
            "status": item.status,
            "starts_at": item.starts_at,
            "expires_at": item.expires_at,
        }
        for item, profile, agent_user in rows
    ]


@router.patch("/admin/subscriptions/{subscription_id}")
def update_subscription(
    subscription_id: int,
    payload: SubscriptionAdminUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    subscription = db.get(Subscription, subscription_id)
    if not subscription:
        raise HTTPException(404, "Subscription not found")
    subscription.status = payload.status
    if payload.expires_at:
        subscription.expires_at = payload.expires_at
    db.commit()
    return {"id": subscription.id, "status": subscription.status, "expires_at": subscription.expires_at}


@router.get("/admin/referrals")
def admin_referrals(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    referrer_agent = aliased(Agent)
    referred_agent = aliased(Agent)
    referrer_user = aliased(User)
    referred_user = aliased(User)
    rows = (
        db.query(Referral, referrer_user, referred_user)
        .join(referrer_agent, referrer_agent.id == Referral.referrer_agent_id)
        .join(referrer_user, referrer_user.id == referrer_agent.user_id)
        .join(referred_agent, referred_agent.id == Referral.referred_agent_id)
        .join(referred_user, referred_user.id == referred_agent.user_id)
        .limit(1000)
        .all()
    )
    return [
        {
            "id": referral.id,
            "referrer": referrer.full_name,
            "referred_agent": referred.full_name,
            "status": referral.status,
            "created_at": referral.created_at,
            "qualified_at": referral.qualified_at,
        }
        for referral, referrer, referred in rows
    ]


@router.get("/admin/collaborations")
def admin_collaborations(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return [
        {
            "id": item.id,
            "match_id": item.match_id,
            "requester_agent_id": item.requester_agent_id,
            "recipient_agent_id": item.recipient_agent_id,
            "status": item.status,
            "created_at": item.created_at,
            "agreement": (
                {
                    "commission_type": agreement.commission_type,
                    "commission_value": float(agreement.commission_value),
                    "status": agreement.status,
                }
                if (agreement := db.query(CommissionAgreement).filter(
                    CommissionAgreement.collaboration_id == item.id
                ).first())
                else None
            ),
        }
        for item in db.query(CollaborationRequest)
        .order_by(CollaborationRequest.created_at.desc())
        .limit(1000)
        .all()
    ]


@router.get("/admin/settings")
def get_platform_settings(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    setting = db.get(PlatformSetting, "payment_instructions")
    return {"payment_instructions": setting.value if setting else ""}


@router.put("/admin/settings")
def update_platform_settings(
    payload: PlatformSettingUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    setting = db.get(PlatformSetting, "payment_instructions")
    if setting:
        setting.value = payload.payment_instructions.strip()
    else:
        db.add(PlatformSetting(key="payment_instructions", value=payload.payment_instructions.strip()))
    db.commit()
    return {"payment_instructions": payload.payment_instructions.strip()}


@router.get("/admin/analytics")
def admin_analytics(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    _expire_subscriptions(db)
    results = {
        "agents": db.query(func.count(Agent.id)).scalar() or 0,
        "properties_total": db.query(func.count(Property.id)).scalar() or 0,
        "properties_pending": db.query(func.count(Property.id))
        .filter(Property.status == "awaiting_confirmation")
        .scalar()
        or 0,
        "properties_approved": db.query(func.count(Property.id))
        .filter(Property.status == "active")
        .scalar()
        or 0,
        "featured_properties": db.query(func.count(Property.id))
        .filter(Property.featured.is_(True), Property.status == "active")
        .scalar()
        or 0,
        "saved_requests": db.query(func.count(ClientPropertyRequest.id)).scalar() or 0,
        "matches": db.query(func.count(PropertyMatch.id)).scalar() or 0,
        "collaborations": db.query(func.count(CollaborationRequest.id)).scalar() or 0,
        "successful_connections": db.query(func.count(PropertyConnection.id))
        .filter(PropertyConnection.status == "successful")
        .scalar()
        or 0,
        "payments_pending": db.query(func.count(PaymentSubmission.id))
        .filter(PaymentSubmission.status == "pending")
        .scalar()
        or 0,
        "active_subscriptions": db.query(func.count(Subscription.id))
        .filter(Subscription.status == "active")
        .scalar()
        or 0,
        "referrals_successful": db.query(func.count(Referral.id))
        .filter(Referral.status == "successful")
        .scalar()
        or 0,
        "enquiries": db.query(func.count(Enquiry.id)).scalar() or 0,
    }
    db.commit()
    return results


@router.patch("/admin/properties/{property_id}/featured")
def admin_feature_property(
    property_id: int,
    payload: FeaturedUpdate,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    prop = db.get(Property, property_id)
    if not prop:
        raise HTTPException(404, "Property not found")
    if payload.featured and prop.status != "active":
        raise HTTPException(409, "Only administrator-approved properties can be featured")
    prop.featured = payload.featured
    db.commit()
    return {"id": prop.id, "featured": prop.featured}
