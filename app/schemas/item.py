from app.schemas.base import ORMResponse, NonNullPatch, UtcDateTime, strip_text
from datetime import date
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

ItemCategory = Literal["textbooks", "electronics", "calculators", "musical_instruments", "sports"]
ItemCondition = Literal["new", "like_new", "good", "fair"]
ItemSort = Literal["newest", "oldest", "deposit_asc", "deposit_desc", "rating", "popular"]


class ItemCreate(BaseModel):
    title: str = Field(..., min_length=3, max_length=100, examples=["Casio FX-991EX Scientific Calculator"])
    description: str = Field(..., min_length=10, max_length=500)
    category: ItemCategory
    condition: ItemCondition
    deposit_kzt: float = Field(default=0.0, ge=0.0, le=100000.0, allow_inf_nan=False)

    _strip = field_validator("title", "description", mode="before")(strip_text)


class ItemUpdate(NonNullPatch):
    title: Optional[str] = Field(None, min_length=3, max_length=100)
    description: Optional[str] = Field(None, min_length=10, max_length=500)
    category: Optional[ItemCategory] = None
    condition: Optional[ItemCondition] = None
    deposit_kzt: Optional[float] = Field(None, ge=0.0, le=100000.0, allow_inf_nan=False)
    is_available: Optional[bool] = None

    _strip = field_validator("title", "description", mode="before")(strip_text)


class ItemResponse(ORMResponse):
    id: int
    title: str
    description: str
    category: ItemCategory
    condition: ItemCondition
    owner_id: int
    is_available: bool
    deposit_kzt: float
    owner_name: str
    owner_rating: float
    owner_reviews_count: int
    image_url: Optional[str] = None
    favorites_count: int = 0
    created_at: Optional[UtcDateTime] = None


class ItemImageUpload(BaseModel):
    """Photo as a data URL (data:image/jpeg;base64,...). The browser resizes it before upload."""
    data_url: str = Field(..., min_length=30, max_length=1_500_000)


class BusyPeriod(BaseModel):
    start_date: date
    end_date: date
    status: Literal["pending", "approved"]
