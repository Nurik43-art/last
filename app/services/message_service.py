from fastapi import HTTPException, status
from sqlalchemy import select

from app.models import Booking, Message, User
from app.services.common import get_record, write_operation
from app.services.notification_service import notify


def _booking_for_chat(session, booking_id: int, current_user: User) -> Booking:
    booking = get_record(session, Booking, booking_id)
    participants = (booking.borrower_id, booking.item.owner_id)
    if current_user.id not in participants and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the borrower and the item owner can read this conversation",
        )
    return booking


class MessageService:
    @staticmethod
    def list_messages(session, booking_id: int, current_user: User, after_id: int = 0):
        _booking_for_chat(session, booking_id, current_user)
        return list(
            session.scalars(
                select(Message)
                .where(Message.booking_id == booking_id, Message.id > after_id)
                .order_by(Message.id)
            )
        )

    @staticmethod
    @write_operation
    def send_message(session, booking_id: int, payload, current_user: User):
        booking = _booking_for_chat(session, booking_id, current_user)
        if current_user.id not in (booking.borrower_id, booking.item.owner_id):
            # Admins can read conversations for moderation but do not take part in them.
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Administrators can read but not post in this conversation")
        if booking.status in ("rejected", "cancelled"):
            raise HTTPException(status.HTTP_409_CONFLICT, f"This booking is {booking.status}; the conversation is closed")
        message = Message(booking_id=booking.id, sender_id=current_user.id, body=payload.body)
        session.add(message)
        recipient = booking.item.owner_id if current_user.id == booking.borrower_id else booking.borrower_id
        notify(
            session, recipient, "new_message",
            f"{current_user.name} wrote about “{booking.item.title}”: {payload.body[:80]}",
            f"/bookings/{booking.id}/chat",
        )
        session.flush()
        return message
