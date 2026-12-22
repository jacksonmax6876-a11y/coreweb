from pathlib import Path
import hashlib
import secrets
from uuid import uuid4
from urllib.parse import unquote, urlparse

from fastapi import FastAPI, Depends, HTTPException, Query, UploadFile, File, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from .database import Base, engine, get_db, SessionLocal
from .config import settings
from .models import Property, Enquiry, Source, User, Agent, Referral
from .schemas import PropertyOut, PropertyCreate, EnquiryIn, SourceIn, RegisterIn, LoginIn, AuthOut, UserOut, PropertyStatusUpdate
from .discovery import import_source
from .security import create_access_token, hash_password, verify_password
from .migrations import migrate_legacy_schema
from .auth import get_current_user, require_agent, require_agent_ready, require_admin
from .platform_api import router as platform_router
from .platform_services import (
    evaluate_referral_rewards,
    match_approved_property,
    property_fingerprint,
)
from .storage import (
    PROPERTY_IMAGE_BUCKET,
    StorageError,
    StorageObjectNotFound,
    download_object,
    public_object_url,
    upload_object,
)

app = FastAPI(title="CoreWeb Propulse NG API", version="0.1.0",
              description="CoreWeb Propulse NG — One Network. More Property Opportunities.")
UPLOAD_DIR = settings.upload_dir
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.include_router(platform_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    migrate_legacy_schema(engine)
    Base.metadata.create_all(bind=engine)
    if settings.database_url.startswith("sqlite"):
        with engine.begin() as connection:
            columns = connection.exec_driver_sql("PRAGMA table_info(properties)").all()
            names = {column[1] for column in columns}
            if "agent_name" not in names:
                connection.exec_driver_sql("ALTER TABLE properties ADD COLUMN agent_name VARCHAR(160)")
            if "agent_phone" not in names:
                connection.exec_driver_sql("ALTER TABLE properties ADD COLUMN agent_phone VARCHAR(40)")
    from .models import PlatformSetting
    with SessionLocal() as db:
        setting = db.get(PlatformSetting, "payment_instructions")
        legacy_setting = db.get(PlatformSetting, "opay_instructions")
        if not setting:
            db.add(PlatformSetting(
                key="payment_instructions",
                value="Contact the platform administrator for payment instructions.",
            ))
        if legacy_setting:
            db.delete(legacy_setting)
        if not setting or legacy_setting:
            db.commit()
@app.get("/api/health")
def health():
    return {"status": "ok", "product": "CoreWeb Propulse NG"}

@app.post("/api/auth/register", response_model=AuthOut, status_code=201)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists")
    user = User(
        full_name=payload.full_name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        role="agent",
    )
    db.add(user)
    db.flush()
    referral_code = secrets.token_urlsafe(9).replace("-", "").replace("_", "").upper()[:12]
    profile = Agent(
        user_id=user.id,
        phone=payload.whatsapp_phone,
        verification_status="unverified",
        referral_code=referral_code,
    )
    db.add(profile)
    db.flush()
    if payload.referral_code:
        referrer = db.query(Agent).filter(Agent.referral_code == payload.referral_code.strip().upper()).first()
        if not referrer:
            raise HTTPException(400, "That referral code is not valid")
        if referrer.user_id == user.id:
            raise HTTPException(400, "You cannot refer your own account")
        db.add(Referral(referrer_agent_id=referrer.id, referred_agent_id=profile.id))
    db.commit()
    db.refresh(user)
    return {"access_token": create_access_token(user.email), "user": user}

@app.post("/api/auth/login", response_model=AuthOut)
def login(payload: LoginIn, db: Session = Depends(get_db)):
    email = str(payload.email).lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    return {"access_token": create_access_token(user.email), "user": user}

@app.get("/api/auth/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return user

@app.post("/api/uploads/image")
async def upload_image(
    request: Request,
    image: UploadFile = File(...),
    agent: User = Depends(require_agent_ready),
):
    allowed_types = {
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/webp": ".webp",
        "image/gif": ".gif",
    }
    suffix = allowed_types.get(image.content_type or "")
    if not suffix:
        raise HTTPException(415, "Choose a JPG, PNG, WEBP or GIF image")
    content = await image.read(5 * 1024 * 1024 + 1)
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(413, "Image must be 5 MB or smaller")
    valid_image = (
        (image.content_type == "image/jpeg" and content.startswith(b"\xff\xd8\xff"))
        or (image.content_type == "image/png" and content.startswith(b"\x89PNG\r\n\x1a\n"))
        or (image.content_type == "image/gif" and content[:6] in (b"GIF87a", b"GIF89a"))
        or (image.content_type == "image/webp" and content[:4] == b"RIFF" and content[8:12] == b"WEBP")
    )
    if not valid_image:
        raise HTTPException(415, "The selected file is not a valid image")
    filename = f"{uuid4().hex}{suffix}"
    if settings.supabase_storage_enabled:
        try:
            await upload_object(PROPERTY_IMAGE_BUCKET, filename, content, image.content_type or "")
        except StorageError as exc:
            raise HTTPException(502, "Property image storage is unavailable. Please try again.") from exc
        image_url = public_object_url(PROPERTY_IMAGE_BUCKET, filename)
    else:
        (UPLOAD_DIR / filename).write_bytes(content)
        image_url = str(request.base_url).rstrip("/") + f"/uploads/{filename}"
    return {"image_url": image_url}

@app.get("/api/properties", response_model=list[PropertyOut])
def list_properties(
    category: str | None = Query(default=None, pattern="^(sale|rent)$"),
    state: str | None = None,
    city: str | None = None,
    property_type: str | None = None,
    min_price: float | None = Query(default=None, ge=0),
    max_price: float | None = Query(default=None, ge=0),
    q: str | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(Property).filter(Property.status == "active")
    if category: query = query.filter(Property.category == category)
    if state: query = query.filter(Property.state.ilike(f"%{state}%"))
    if city: query = query.filter(Property.city.ilike(f"%{city}%"))
    if property_type: query = query.filter(Property.property_type.ilike(f"%{property_type}%"))
    if min_price is not None: query = query.filter(Property.price >= min_price)
    if max_price is not None: query = query.filter(Property.price <= max_price)
    if q: query = query.filter(or_(Property.title.ilike(f"%{q}%"), Property.description.ilike(f"%{q}%"), Property.area.ilike(f"%{q}%")))
    return query.order_by(Property.featured.desc(), Property.created_at.desc()).limit(limit).all()

@app.get("/api/properties/{property_id}", response_model=PropertyOut)
def get_property(property_id: int, db: Session = Depends(get_db)):
    prop = db.query(Property).filter(
        Property.id == property_id,
        Property.status == "active",
    ).first()
    if not prop: raise HTTPException(404, "Property not found")
    return prop

@app.post("/api/properties", response_model=PropertyOut)
def create_property(
    payload: PropertyCreate,
    request: Request,
    db: Session = Depends(get_db),
    agent: User = Depends(require_agent_ready),
):
    profile = db.query(Agent).filter(Agent.user_id == agent.id).first()
    if not profile:
        raise HTTPException(409, "Complete your agent profile before listing a property")
    values = payload.model_dump()
    fingerprint = property_fingerprint(values)
    image_url = urlparse(str(payload.image_url))
    if settings.supabase_storage_enabled:
        storage_origin = urlparse(settings.supabase_url)
        public_prefix = f"/storage/v1/object/public/{PROPERTY_IMAGE_BUCKET}/"
        object_key = unquote(image_url.path[len(public_prefix):])
        if (
            image_url.scheme != "https"
            or image_url.netloc.lower() != storage_origin.netloc.lower()
            or not image_url.path.startswith(public_prefix)
            or image_url.query
            or image_url.fragment
            or not object_key
            or Path(object_key).name != object_key
        ):
            raise HTTPException(422, "Upload the property photo from your device before submitting")
        try:
            image_content = download_object(PROPERTY_IMAGE_BUCKET, object_key)
        except StorageObjectNotFound as exc:
            raise HTTPException(422, "The uploaded property photo could not be found") from exc
        except StorageError as exc:
            raise HTTPException(502, "Property image storage is unavailable. Please try again.") from exc
    else:
        origin = urlparse(str(request.base_url))
        if image_url.netloc != origin.netloc or not image_url.path.startswith("/uploads/"):
            raise HTTPException(422, "Upload the property photo from your device before submitting")
        image_path = UPLOAD_DIR / Path(image_url.path).name
        if not image_path.is_file():
            raise HTTPException(422, "The uploaded property photo could not be found")
        image_content = image_path.read_bytes()
    image_sha256 = hashlib.sha256(image_content).hexdigest()
    duplicate = db.query(Property.id).filter(
        or_(
            Property.listing_fingerprint == fingerprint,
            Property.image_sha256 == image_sha256,
        )
    ).first()
    if duplicate:
        raise HTTPException(409, "This property or its photo appears to duplicate an existing listing")
    profile.agency_name = payload.agency_name.strip()
    prop = Property(
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category,
        property_type=payload.property_type.strip(),
        price=payload.price,
        state=payload.state.strip(),
        city=payload.city.strip(),
        area=payload.area.strip(),
        bedrooms=payload.bedrooms,
        bathrooms=payload.bathrooms,
        image_url=str(payload.image_url) if payload.image_url else None,
        source_name=profile.agency_name,
        agent_name=agent.full_name,
        agent_phone=profile.phone,
        owner_agent_id=profile.id,
        listing_fingerprint=fingerprint,
        image_sha256=image_sha256,
        status="awaiting_confirmation",
    )
    db.add(prop)
    db.commit()
    db.refresh(prop)
    return prop

@app.post("/api/enquiries")
def create_enquiry(payload: EnquiryIn, db: Session = Depends(get_db)):
    prop = db.query(Property).filter(Property.id == payload.property_id).first()
    if not prop: raise HTTPException(404, "Property not found")
    enquiry = Enquiry(**payload.model_dump())
    db.add(enquiry)
    db.commit()
    db.refresh(enquiry)
    return {"id": enquiry.id, "status": enquiry.status, "message": "Enquiry received."}

@app.get("/api/admin/dashboard")
def admin_dashboard(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    recent_users = db.query(User).order_by(User.created_at.desc()).limit(8).all()
    return {
        "users": db.query(func.count(User.id)).filter(User.role.in_(["agent", "admin"])).scalar() or 0,
        "agents": db.query(func.count(User.id)).filter(User.role == "agent").scalar() or 0,
        "properties": db.query(func.count(Property.id)).scalar() or 0,
        "pending_properties": db.query(func.count(Property.id)).filter(Property.status == "awaiting_confirmation").scalar() or 0,
        "enquiries": db.query(func.count(Enquiry.id)).scalar() or 0,
        "sources": db.query(func.count(Source.id)).scalar() or 0,
        "recent_users": [
            {"id": user.id, "full_name": user.full_name, "email": user.email, "role": user.role, "created_at": user.created_at}
            for user in recent_users
        ],
        "recent_properties": db.query(Property).order_by(Property.created_at.desc()).limit(8).all(),
    }

@app.get("/api/admin/sources")
def list_sources(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    return db.query(Source).order_by(Source.id.desc()).all()

@app.get("/api/admin/properties", response_model=list[PropertyOut])
def admin_properties(
    status: str | None = Query(default=None, pattern="^(active|agent_confirmed|awaiting_confirmation|rejected)$"),
    limit: int = Query(default=100, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    query = db.query(Property)
    if status:
        query = query.filter(Property.status == status)
    return query.order_by(Property.created_at.desc()).limit(limit).all()

@app.post("/api/admin/sources")
def add_source(payload: SourceIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    source = Source(
        name=payload.name,
        feed_url=str(payload.feed_url),
        permission_status=payload.permission_status,
        attribution_text=payload.attribution_text,
        active=False,
    )
    db.add(source)
    db.commit()
    db.refresh(source)
    return source

@app.post("/api/admin/discovery/run/{source_id}")
def run_discovery(source_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    source = db.query(Source).filter(Source.id == source_id).first()
    if not source: raise HTTPException(404, "Source not found")
    try:
        return import_source(db, source)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(502, f"Import failed: {type(exc).__name__}")

@app.patch("/api/admin/properties/{property_id}/status", response_model=PropertyOut)
def update_property_status(
    property_id: int,
    payload: PropertyStatusUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    prop = db.query(Property).filter(Property.id == property_id).first()
    if not prop:
        raise HTTPException(404, "Property not found")
    prop.status = payload.status
    db.commit()
    db.refresh(prop)
    if prop.status == "active":
        match_approved_property(db, prop)
        if prop.owner_agent_id:
            evaluate_referral_rewards(db, prop.owner_agent_id)
        db.commit()
    return prop
