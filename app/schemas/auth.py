from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.schemas.base import strip_text
from app.schemas.user import UserResponse, validate_password_value


class RegisterRequest(BaseModel):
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
        description="Account password (8 to 72 UTF-8 bytes)",
        examples=["StrongPass123!"],
    )

    _strip = field_validator("name", mode="before")(strip_text)

    @field_validator("password")
    @classmethod
    def validate_password(cls, value: str) -> str:
        return validate_password_value(value)


class LoginRequest(BaseModel):
    email: EmailStr = Field(..., examples=["alikhan@uni.edu.kz"])
    password: str = Field(..., min_length=1, max_length=72, examples=["StudentPass123!"])


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserResponse
