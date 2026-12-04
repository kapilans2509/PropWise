from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

LeadStatus = Literal["new", "qualified", "high_intent", "follow_up", "not_suitable", "converted", "lost"]
PropertyType = Literal["apartment", "villa", "independent_house", "plot", "studio", "penthouse", "row_house", "commercial"]


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = None


class LoginIn(BaseModel):
    email: str = Field(max_length=200)  # not EmailStr: sign-in only looks the address up
    password: str = Field(max_length=128)


class UserOut(ORM):
    id: int
    name: str
    email: str
    role: str
    phone: str | None
    is_active: bool


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- agent contracts ----------
class LeadRequirements(BaseModel):
    """Output of the Lead Intelligence Agent. Every field is None unless the customer said it."""

    name: str | None = None
    phone: str | None = None
    location: str | None = None
    city: str | None = None
    property_type: PropertyType | None = None
    bedrooms: int | None = Field(None, ge=0, le=10)
    budget_min: int | None = Field(None, ge=0)
    budget_max: int | None = Field(None, ge=0)
    intent: Literal["buy", "rent"] | None = None
    amenities: list[str] = []
    timeline: str | None = None
    additional_requirements: str | None = None


class Qualification(BaseModel):
    status: Literal["new", "qualified", "high_intent", "follow_up", "not_suitable"]
    reasons: list[str]
    missing_fields: list[str] = []


class MatchResult(BaseModel):
    property_id: int
    code: str
    title: str
    location: str
    city: str
    price: int
    listing_type: str
    bedrooms: int | None
    score: float
    reasons: list[str]


class QualifyIn(BaseModel):
    lead_id: int | None = None
    message: str | None = Field(None, max_length=4000)


class MatchIn(BaseModel):
    lead_id: int
    limit: int = Field(5, ge=1, le=20)


class GenerateIn(BaseModel):
    lead_id: int
    create_approval: bool = True


# ---------- leads ----------
class LeadBase(BaseModel):
    name: str | None = Field(None, max_length=120)
    phone: str | None = Field(None, max_length=30)
    email: EmailStr | None = None
    source: Literal["whatsapp", "manual", "import"] = "manual"
    status: LeadStatus = "new"
    location: str | None = None
    city: str | None = None
    property_type: PropertyType | None = None
    bedrooms: int | None = Field(None, ge=0, le=10)
    budget_min: int | None = Field(None, ge=0)
    budget_max: int | None = Field(None, ge=0)
    intent: Literal["buy", "rent"] | None = None
    amenities: list[str] = []
    timeline: str | None = None
    additional_requirements: str | None = None
    assigned_to_id: int | None = None


class LeadCreate(LeadBase):
    pass


class LeadUpdate(BaseModel):
    name: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    status: LeadStatus | None = None
    location: str | None = None
    city: str | None = None
    property_type: PropertyType | None = None
    bedrooms: int | None = Field(None, ge=0, le=10)
    budget_min: int | None = Field(None, ge=0)
    budget_max: int | None = Field(None, ge=0)
    intent: Literal["buy", "rent"] | None = None
    amenities: list[str] | None = None
    timeline: str | None = None
    additional_requirements: str | None = None
    assigned_to_id: int | None = None


class NoteOut(ORM):
    id: int
    body: str
    author_id: int | None
    created_at: datetime


class LeadOut(LeadBase, ORM):
    id: int
    qualification_reasons: list[str]
    is_demo: bool
    created_at: datetime
    updated_at: datetime
    first_response_at: datetime | None
    converted_at: datetime | None


class LeadDetail(LeadOut):
    notes: list[NoteOut]


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


# ---------- properties ----------
class PropertyBase(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    location: str = Field(min_length=1, max_length=120)
    city: str = Field(min_length=1, max_length=80)
    property_type: PropertyType
    listing_type: Literal["sale", "rent"] = "sale"
    price: int = Field(gt=0)
    bedrooms: int | None = Field(None, ge=0, le=10)
    bathrooms: int | None = Field(None, ge=0, le=10)
    area_sqft: int | None = Field(None, gt=0)
    amenities: list[str] = []
    furnishing: Literal["unfurnished", "semi_furnished", "furnished"] | None = None
    availability: Literal["available", "on_hold", "sold", "rented"] = "available"
    images: list[str] = []
    contact_name: str | None = None
    contact_phone: str | None = None


class PropertyCreate(PropertyBase):
    code: str | None = Field(None, max_length=40)


class PropertyUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    location: str | None = None
    city: str | None = None
    property_type: PropertyType | None = None
    listing_type: Literal["sale", "rent"] | None = None
    price: int | None = Field(None, gt=0)
    bedrooms: int | None = Field(None, ge=0, le=10)
    bathrooms: int | None = Field(None, ge=0, le=10)
    area_sqft: int | None = Field(None, gt=0)
    amenities: list[str] | None = None
    furnishing: Literal["unfurnished", "semi_furnished", "furnished"] | None = None
    availability: Literal["available", "on_hold", "sold", "rented"] | None = None
    images: list[str] | None = None
    contact_name: str | None = None
    contact_phone: str | None = None


class PropertyOut(PropertyBase, ORM):
    id: int
    code: str
    is_demo: bool
    created_at: datetime


# ---------- conversations / approvals ----------
class MessageOut(ORM):
    id: int
    direction: str
    msg_type: str
    body: str
    status: str
    simulated: bool
    provider_message_id: str | None
    error: str | None
    created_at: datetime


class ConversationOut(ORM):
    id: int
    lead_id: int
    lead_name: str | None = None
    lead_phone: str | None = None
    lead_status: str | None = None
    last_message_at: datetime | None
    last_message: str | None = None
    pending_approvals: int = 0


class ApprovalOut(ORM):
    id: int
    lead_id: int
    kind: str
    draft: str
    final_text: str | None
    status: str
    reviewer_id: int | None
    decided_at: datetime | None
    error: str | None
    context: dict
    created_at: datetime
    lead_name: str | None = None
    lead_phone: str | None = None


class ApproveIn(BaseModel):
    text: str | None = Field(None, min_length=1, max_length=4096)


class RejectIn(BaseModel):
    reason: str | None = Field(None, max_length=500)


class SendIn(BaseModel):
    approval_id: int


class SimulateIn(BaseModel):
    phone: str = Field(min_length=8, max_length=20, pattern=r"^\+?\d{8,15}$")
    text: str = Field(min_length=1, max_length=4000)
    name: str | None = Field(None, max_length=120)


# ---------- follow-ups / visits ----------
class FollowUpIn(BaseModel):
    lead_id: int
    due_at: datetime
    note: str | None = Field(None, max_length=1000)


class FollowUpOut(ORM):
    id: int
    lead_id: int
    due_at: datetime
    note: str | None
    status: str
    completed_at: datetime | None
    created_at: datetime
    lead_name: str | None = None


class SiteVisitIn(BaseModel):
    lead_id: int
    property_id: int
    scheduled_at: datetime
    notes: str | None = Field(None, max_length=1000)


class SiteVisitOut(ORM):
    id: int
    lead_id: int
    property_id: int
    scheduled_at: datetime
    status: str
    calendar_provider: str
    calendar_event_id: str | None
    notes: str | None
    lead_name: str | None = None
    property_title: str | None = None


class SiteVisitUpdate(BaseModel):
    status: Literal["scheduled", "completed", "cancelled", "no_show"]


# ---------- documents ----------
class DocumentOut(ORM):
    id: int
    property_id: int | None
    filename: str
    content_type: str
    size_bytes: int
    doc_type: str
    extracted: dict
    created_at: datetime


class DocQueryIn(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    property_id: int | None = None
    document_ids: list[int] | None = None


class Citation(BaseModel):
    document_id: int
    filename: str
    page: int
    excerpt: str


class DocQueryOut(BaseModel):
    answer: str
    answered: bool
    citations: list[Citation]
    missing: list[str]
    provider: str


# ---------- onboarding ----------
class AgencyIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    primary_city: str = "Bengaluru"
    cities: list[str] = []
    rera_number: str | None = None
    whatsapp_display_number: str | None = None
    reply_signature: str | None = Field(None, max_length=200)


class AgencyOut(AgencyIn, ORM):
    id: int
