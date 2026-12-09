from typing import List, Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas.booking import (
    BookingCreate,
    BookingResponse,
    BookingStatus,
    BookingStatusUpdate,
)
from app.schemas.social import MessageCreate, MessageResponse
from app.services.booking_service import BookingService
from app.services.message_service import MessageService

router = APIRouter(prefix="/bookings", tags=["Bookings"])


@router.get("", response_model=List[BookingResponse])
def get_bookings(
    item_id: Optional[int] = None,
    borrower_id: Optional[int] = None,
    status_filter: Optional[BookingStatus] = None,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return BookingService.list_bookings(session, current_user, item_id, borrower_id, status_filter)


@router.get("/{booking_id}", response_model=BookingResponse)
def get_booking(
    booking_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return BookingService.get_booking(session, booking_id, current_user)


@router.post("", response_model=BookingResponse, status_code=status.HTTP_201_CREATED)
def create_booking(
    payload: BookingCreate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return BookingService.create_booking(session, payload, current_user)


@router.patch("/{booking_id}/status", response_model=BookingResponse)
def change_booking_status(
    booking_id: int,
    payload: BookingStatusUpdate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return BookingService.update_booking_status(session, booking_id, payload, current_user)


@router.get("/{booking_id}/messages", response_model=List[MessageResponse], tags=["Chat"])
def get_messages(
    booking_id: int,
    after_id: int = Query(0, ge=0, description="Only messages newer than this id (for polling)"),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return MessageService.list_messages(session, booking_id, current_user, after_id)


@router.post("/{booking_id}/messages", response_model=MessageResponse, status_code=status.HTTP_201_CREATED, tags=["Chat"])
def send_message(
    booking_id: int,
    payload: MessageCreate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return MessageService.send_message(session, booking_id, payload, current_user)
