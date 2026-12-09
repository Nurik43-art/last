from app.schemas.base import ORMResponse, NonNullPatch, UtcDateTime, strip_text
from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

BookingStatus = Literal["pending", "approved", "rejected", "returned", "cancelled"]


class BookingCreate(BaseModel):
    item_id: int = Field(..., gt=0)
    start_date: date
    end_date: date
    purpose: str = Field(..., min_length=5, max_length=250, examples=["Need for Digital Logic lab project"])

    _strip = field_validator("purpose", mode="before")(strip_text)

    @model_validator(mode="after")
    def validate_dates(self):
        if self.start_date < date.today():
            raise ValueError("start_date cannot be in the past")
        if self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        if (self.end_date - self.start_date).days > 14:
            raise ValueError("Maximum borrowing duration is 14 days")
        return self


class BookingStatusUpdate(BaseModel):
    status: BookingStatus


class BookingResponse(ORMResponse):
    id: int
    item_id: int
    borrower_id: int
    start_date: date
    end_date: date
    status: BookingStatus
    purpose: str
    item_title: str
    item_owner_id: int
    item_owner_name: str
    borrower_name: str
    has_review: bool
    is_overdue: bool = False
    days_left: Optional[int] = None
    messages_count: int = 0
    created_at: Optional[UtcDateTime] = None
