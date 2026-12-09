from typing import List

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models import User
from app.schemas.review import ReviewCreate, ReviewResponse
from app.schemas.social import PublicUserResponse
from app.schemas.user import UserCreate, UserResponse, UserUpdate
from app.services.user_review_service import UserReviewService

router = APIRouter(tags=["Users & Reviews"])


@router.get("/users", response_model=List[UserResponse])
def get_users(
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
):
    return UserReviewService.list_users(session)


@router.get("/users/{user_id}/public", response_model=PublicUserResponse)
def get_public_profile(user_id: int, session: Session = Depends(get_db)):
    """Lender card visible to everyone: name, rating and activity, never email or student ID."""
    return UserReviewService.public_profile(session, user_id)


@router.get("/users/{user_id}/reviews", response_model=List[ReviewResponse])
def get_reviews_about_user(user_id: int, session: Session = Depends(get_db)):
    return UserReviewService.reviews_about_user(session, user_id)


@router.get("/users/{user_id}", response_model=UserResponse)
def get_user(
    user_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return UserReviewService.get_user(session, user_id, current_user)


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserCreate,
    _: User = Depends(require_admin),
    session: Session = Depends(get_db),
):
    return UserReviewService.create_user(session, payload)


@router.patch("/users/{user_id}", response_model=UserResponse)
def update_user(
    user_id: int,
    payload: UserUpdate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return UserReviewService.update_user(session, user_id, payload, current_user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int,
    current_user: User = Depends(require_admin),
    session: Session = Depends(get_db),
):
    UserReviewService.delete_user(session, user_id, current_user)


@router.post("/reviews", response_model=ReviewResponse, status_code=status.HTTP_201_CREATED)
def create_review(
    payload: ReviewCreate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return UserReviewService.create_review(session, payload, current_user)


@router.get("/items/{item_id}/reviews", response_model=List[ReviewResponse])
def get_item_reviews(item_id: int, session: Session = Depends(get_db)):
    return UserReviewService.list_item_reviews(session, item_id)
