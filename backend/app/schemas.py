import re

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, HttpUrl, field_validator, model_validator
from typing import Literal

class PropertyOut(BaseModel):
    id: int
    title: str
    description: str
    category: str
    property_type: str
    price: float
    currency: str
    state: str
    city: str
    area: str
    bedrooms: int
    bathrooms: int
    image_url: str | None
    source_url: str | None
    source_name: str
    agent_name: str | None
    agent_phone: str | None
    status: str
    owner_agent_id: int | None
    featured: bool
    class Config:
        from_attributes = True

class EnquiryIn(BaseModel):
    property_id: int
    buyer_name: str = Field(min_length=2, max_length=160)
    buyer_email: EmailStr
    buyer_phone: str = Field(min_length=7, max_length=40)
    message: str = Field(min_length=10, max_length=3000)

class PropertyCreate(BaseModel):
    title: str = Field(min_length=5, max_length=255)
    description: str = Field(min_length=10, max_length=3000)
    category: Literal["sale", "rent"]
    property_type: str = Field(min_length=2, max_length=60)
    price: float = Field(gt=0)
    state: str = Field(min_length=2, max_length=80)
    city: str = Field(min_length=2, max_length=100)
    area: str = Field(max_length=120, default="")
    bedrooms: int = Field(ge=0, le=100)
    bathrooms: int = Field(ge=0, le=100)
    image_url: HttpUrl
    agent_name: str = Field(min_length=2, max_length=160)
    agency_name: str = Field(min_length=2, max_length=180)
    agent_phone: str = Field(min_length=7, max_length=40)

class SourceIn(BaseModel):
    name: str
    feed_url: HttpUrl
    permission_status: Literal["pending", "approved", "rejected"] = "pending"
    attribution_text: str | None = None

class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    account_type: Literal["agent"] = "agent"
    whatsapp_phone: str | None = Field(default=None, min_length=7, max_length=40)
    referral_code: str | None = Field(default=None, max_length=32)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be no more than 72 bytes")
        return value

    @field_validator("whatsapp_phone")
    @classmethod
    def validate_whatsapp_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        digits = re.sub(r"[^0-9]", "", value)
        if not re.fullmatch(r"\+?[0-9\s().-]+", value) or not 7 <= len(digits) <= 15:
            raise ValueError("Enter a valid WhatsApp number, including country code")
        return value

    @model_validator(mode="after")
    def require_agent_whatsapp(self):
        if self.account_type == "agent" and not self.whatsapp_phone:
            raise ValueError("A WhatsApp number is required for agent accounts")
        return self

class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)

class UserOut(BaseModel):
    id: int
    full_name: str
    email: str
    role: str
    whatsapp_phone: str | None = None

    class Config:
        from_attributes = True

class AuthOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut

class PropertyStatusUpdate(BaseModel):
    status: Literal["active", "agent_confirmed", "awaiting_confirmation", "rejected"]


class WhatsAppUpdate(BaseModel):
    whatsapp_phone: str = Field(min_length=7, max_length=40)

    @field_validator("whatsapp_phone")
    @classmethod
    def validate_whatsapp_phone(cls, value: str) -> str:
        value = value.strip()
        digits = re.sub(r"[^0-9]", "", value)
        if not re.fullmatch(r"\+?[0-9\s().-]+", value) or not 7 <= len(digits) <= 15:
            raise ValueError("Enter a valid WhatsApp number, including country code")
        return value


class ClientPropertyRequestIn(BaseModel):
    client_reference: str = Field(min_length=2, max_length=120)
    category: Literal["sale", "rent"]
    property_type: str | None = Field(default=None, max_length=60)
    state: str = Field(min_length=2, max_length=80)
    city: str = Field(min_length=2, max_length=100)
    min_price: float | None = Field(default=None, ge=0)
    max_price: float = Field(gt=0)
    min_bedrooms: int = Field(default=0, ge=0, le=100)
    notes: str = Field(default="", max_length=2000)

    @model_validator(mode="after")
    def validate_price_range(self):
        if self.min_price is not None and self.min_price > self.max_price:
            raise ValueError("Minimum price cannot exceed maximum price")
        return self


class CollaborationIn(BaseModel):
    match_id: int
    commission_type: Literal["percent", "fixed"]
    commission_value: float = Field(gt=0)
    terms: str = Field(default="", max_length=3000)

    @model_validator(mode="after")
    def validate_commission(self):
        if self.commission_type == "percent" and self.commission_value > 100:
            raise ValueError("Commission percentage cannot exceed 100")
        return self


class CollaborationDecision(BaseModel):
    accept: bool
    message: str = Field(default="", max_length=2000)


class PaymentReviewIn(BaseModel):
    approved: bool
    admin_note: str = Field(default="", max_length=1000)


class PushSubscriptionIn(BaseModel):
    endpoint: HttpUrl
    keys: dict[str, str]


class ClientRequestStatus(BaseModel):
    status: Literal["open", "closed"]


class FeaturedUpdate(BaseModel):
    featured: bool


class PlatformSettingUpdate(BaseModel):
    payment_instructions: str = Field(min_length=8, max_length=500)


class SubscriptionAdminUpdate(BaseModel):
    status: Literal["active", "cancelled", "expired"]
    expires_at: datetime | None = None


class AgentVerificationUpdate(BaseModel):
    verification_status: Literal["unverified", "verified", "suspended"]


class AgentSearchAccessUpdate(BaseModel):
    enabled: bool


class CollaborationPreferenceUpdate(BaseModel):
    enabled: bool
