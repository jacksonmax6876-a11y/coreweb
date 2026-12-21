"""Permission-based JSON feed importer.

A source must be approved and active before it can be imported.
Expected feed shape:
[
  {
    "external_id": "listing-123",
    "title": "Three bedroom apartment",
    "category": "rent",
    "property_type": "Apartment",
    "price": 4500000,
    "state": "Lagos",
    "city": "Ikeja",
    "area": "Alausa",
    "bedrooms": 3,
    "bathrooms": 3,
    "description": "...",
    "image_url": "https://...",
    "listing_url": "https://..."
  }
]
Only store image URLs if the feed agreement permits display/rehosting.
"""
from datetime import datetime, timezone
import httpx
from sqlalchemy.orm import Session
from .models import Source, Property

ALLOWED_CATEGORIES = {"sale", "rent"}

def import_source(db: Session, source: Source) -> dict:
    if source.permission_status != "approved" or not source.active:
        raise ValueError("Source must be approved and active before importing.")
    response = httpx.get(source.feed_url, timeout=25, follow_redirects=True)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        raise ValueError("Feed must return a JSON array.")
    created = updated = skipped = 0
    for item in payload:
        try:
            external_id = str(item["external_id"])
            category = str(item["category"]).lower()
            if category not in ALLOWED_CATEGORIES:
                skipped += 1
                continue
            record = db.query(Property).filter_by(
                source_name=source.name, source_external_id=external_id
            ).first()
            values = dict(
                title=str(item["title"])[:255],
                description=str(item.get("description", "")),
                category=category,
                property_type=str(item.get("property_type", "Other"))[:60],
                price=float(item["price"]),
                state=str(item["state"])[:80],
                city=str(item["city"])[:100],
                area=str(item.get("area", ""))[:120],
                bedrooms=int(item.get("bedrooms", 0)),
                bathrooms=int(item.get("bathrooms", 0)),
                image_url=item.get("image_url"),
                source_url=item.get("listing_url"),
                source_name=source.name,
                source_external_id=external_id,
                status="awaiting_confirmation",
                last_checked_at=datetime.now(timezone.utc),
            )
            if record:
                for key, value in values.items():
                    setattr(record, key, value)
                updated += 1
            else:
                db.add(Property(**values))
                created += 1
        except (KeyError, TypeError, ValueError):
            skipped += 1
    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped}
