from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user import UserResponse
from app.rate_limit import login_limiter
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, session: Session = Depends(get_db)):
    return AuthService.register(session, payload)


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={429: {"description": "Too many failed attempts for this email from this address"}},
)
def login(payload: LoginRequest, request: Request, session: Session = Depends(get_db)):
    key = (request.client.host if request.client else "unknown", str(payload.email).lower())
    wait = login_limiter.retry_after(key)
    if wait:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Too many failed login attempts. Try again in {max(wait // 60, 1)} min.",
            headers={"Retry-After": str(wait)},
        )
    try:
        result = AuthService.login(session, payload)
    except HTTPException as exc:
        if exc.status_code == status.HTTP_401_UNAUTHORIZED:
            login_limiter.record_failure(key)
        raise
    login_limiter.reset(key)
    return result


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user
