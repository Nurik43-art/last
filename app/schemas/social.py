"""Schemas for chat messages, notifications, public profiles and statistics."""
from typing import Dict, List, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.base import ORMResponse, UtcDateTime, strip_text

NotificationKind = Literal[
    "booking_requested", "booking_approved", "booking_rejected", "booking_cancelled",
    "booking_returned", "review_received", "new_message",
]


class MessageCreate(BaseModel):
    body: str = Field(..., min_length=1, max_length=1000, examples=["Can we meet at the library at 3 pm?"])

    _strip = field_validator("body", mode="before")(strip_text)


class MessageResponse(ORMResponse):
    id: int
    booking_id: int
    sender_id: int
    sender_name: str
    body: str
    created_at: UtcDateTime


class NotificationResponse(ORMResponse):
    id: int
    kind: NotificationKind
    message: str
    link: str
    is_read: bool
    created_at: UtcDateTime


class UnreadCount(BaseModel):
    unread: int


class PublicUserResponse(BaseModel):
    """What any visitor may see about a lender: no email or student ID."""
    id: int
    name: str
    rating: float
    reviews_count: int
    items_count: int
    completed_loans: int


class CountByKey(BaseModel):
    key: str
    count: int


class TopLender(BaseModel):
    id: int
    name: str
    completed_loans: int
    rating: float


class AdminStats(BaseModel):
    users: int
    active_users: int
    items: int
    available_items: int
    bookings: int
    overdue: int
    reviews: int
    average_rating: float
    approval_rate: float = Field(..., description="Share of decided requests that were approved, 0..1")
    bookings_by_status: Dict[str, int]
    items_by_category: List[CountByKey]
    bookings_per_week: List[CountByKey]
    top_lenders: List[TopLender]


class MyStats(BaseModel):
    items_listed: int
    times_lent: int
    times_borrowed: int
    active_loans: int
    pending_requests: int
    overdue: int
    favorites: int
    rating: float
    reviews_count: int
