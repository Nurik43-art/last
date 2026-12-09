from typing import Literal, Optional

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.base import NonNullPatch, ORMResponse, strip_text

UserRole = Literal["user", "admin"]


def validate_password_value(value: str) -> str:
    if not value.strip():
        raise ValueError("Password cannot be blank or whitespace only")
    if len(value) < 8:
        raise ValueError("Password must be at least 8 characters long")
    if len(value.encode("utf-8")) > 72:
        raise ValueError("Password cannot exceed 72 UTF-8 bytes")
    return value


class UserCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=60, examples=["Aruzhan Sadykova"])
    email: EmailStr = Field(..., examples=["aruzhan@uni.edu.kz"])
    student_id: str = Field(
        ...,
        pattern=r"^\d{9}$",
        description="Must be exactly 9 digits",
        examples=["240103099"],
    )
    password: str = Field(
        ...,
        min_length=8,
        max_length=72,
        description="User password (8 to 72 UTF-8 bytes)",
        examples=["StrongPass123!"],
    )
    role: UserRole = Field(default="user", description="User role: 'user' or 'admin'")
    is_active: bool = Field(default=True)

    _strip = field_validator("name", mode="before")(strip_text)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_value(value)


class UserUpdate(NonNullPatch):
    name: Optional[str] = Field(None, min_length=2, max_length=60)
    email: Optional[EmailStr] = None
    password: Optional[str] = Field(None, min_length=8, max_length=72)
    role: Optional[UserRole] = None
    is_active: Optional[bool] = None

    _strip = field_validator("name", mode="before")(strip_text)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: Optional[str]) -> Optional[str]:
        if value is not None:
            return validate_password_value(value)
        return value


class UserResponse(ORMResponse):
    id: int
    name: str
    email: EmailStr
    student_id: str
    role: UserRole
    is_active: bool
    rating: float
    reviews_count: int
