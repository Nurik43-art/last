from typing import List

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas.social import NotificationResponse, UnreadCount
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=List[NotificationResponse])
def list_notifications(
    unread_only: bool = False,
    limit: int = Query(30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return NotificationService.list_for(session, current_user, unread_only, limit)


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(current_user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    """Cheap endpoint the frontend polls every 30 s for the bell badge."""
    return {"unread": NotificationService.unread_count(session, current_user)}


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_read(
    notification_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return NotificationService.mark_read(session, notification_id, current_user)


@router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def mark_all_read(current_user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    NotificationService.mark_all_read(session, current_user)
