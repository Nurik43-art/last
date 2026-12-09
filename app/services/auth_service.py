from fastapi import HTTPException, status
from sqlalchemy import select

from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest
from app.security import create_access_token, hash_password, verify_password
from app.services.common import write_operation


class AuthService:
    @staticmethod
    @write_operation
    def register(session, payload: RegisterRequest) -> User:
        normalized_email = str(payload.email).lower()
        if session.scalar(select(User.id).where(User.email == normalized_email)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email already exists",
            )
        if session.scalar(select(User.id).where(User.student_id == payload.student_id)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this student_id already exists",
            )

        user = User(
            name=payload.name,
            email=normalized_email,
            student_id=payload.student_id,
            password_hash=hash_password(payload.password),
            role="user",
            is_active=True,
        )
        session.add(user)
        session.flush()
        return user

    @staticmethod
    def login(session, payload: LoginRequest) -> dict:
        normalized_email = str(payload.email).lower()
        user = session.scalar(select(User).where(User.email == normalized_email))
        if user is None or not verify_password(payload.password, user.password_hash):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="User account is inactive",
            )

        access_token, expires_in = create_access_token(
            subject=str(user.id),
            role=user.role,
            email=user.email,
        )
        return {
            "access_token": access_token,
            "token_type": "bearer",
            "expires_in": expires_in,
            "user": user,
        }
