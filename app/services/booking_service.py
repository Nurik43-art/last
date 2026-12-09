from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import or_, select

from app.models import Booking, Item, User
from app.schemas.booking import BookingCreate, BookingStatusUpdate
from app.services.common import get_record, write_operation
from app.services.notification_service import notify


class BookingService:
    @staticmethod
    def list_bookings(
        session,
        current_user: User,
        item_id: Optional[int] = None,
        borrower_id: Optional[int] = None,
        status_filter: Optional[str] = None,
    ):
        query = select(Booking).order_by(Booking.id)
        if current_user.role != "admin":
            query = query.join(Item, Booking.item_id == Item.id).where(
                or_(Booking.borrower_id == current_user.id, Item.owner_id == current_user.id)
            )
        if item_id is not None:
            query = query.where(Booking.item_id == item_id)
        if borrower_id is not None:
            query = query.where(Booking.borrower_id == borrower_id)
        if status_filter is not None:
            query = query.where(Booking.status == status_filter)
        return list(session.scalars(query))

    @staticmethod
    def get_booking(session, booking_id: int, current_user: User):
        booking = get_record(session, Booking, booking_id)
        if current_user.role != "admin" and current_user.id not in (
            booking.borrower_id,
            booking.item.owner_id,
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You do not have permission to view this booking",
            )
        return booking

    @staticmethod
    @write_operation
    def create_booking(session, payload: BookingCreate, current_user: User):
        item = get_record(session, Item, payload.item_id, lock=True)
        if item.owner_id == current_user.id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Item owner cannot borrow their own item",
            )
        if not item.is_available:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Item is currently marked as unavailable",
            )
        existing = session.scalar(
            select(Booking)
            .where(
                Booking.item_id == payload.item_id,
                Booking.status.in_(("pending", "approved")),
                Booking.start_date <= payload.end_date,
                Booking.end_date >= payload.start_date,
            )
            .limit(1)
        )
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Date conflict with existing booking #{existing.id}",
            )

        new_booking = Booking(
            **payload.model_dump(),
            borrower_id=current_user.id,
            status="pending",
        )
        session.add(new_booking)
        session.flush()
        notify(
            session, item.owner_id, "booking_requested",
            f"{current_user.name} wants to borrow “{item.title}” "
            f"({payload.start_date:%d.%m}–{payload.end_date:%d.%m})",
            "/bookings",
        )
        return new_booking

    @staticmethod
    @write_operation
    def update_booking_status(
        session,
        booking_id: int,
        payload: BookingStatusUpdate,
        current_user: User,
    ):
        booking = get_record(session, Booking, booking_id)
        item = get_record(session, Item, booking.item_id, lock=True)
        session.refresh(booking)
        current_status = booking.status
        target_status = payload.status
        is_admin = current_user.role == "admin"

        if target_status == "cancelled":
            if current_user.id != booking.borrower_id and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only the borrower or an administrator can cancel this booking request",
                )
            if current_status != "pending":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Only pending bookings can be cancelled",
                )
        elif target_status in ("approved", "rejected", "returned"):
            if current_user.id != item.owner_id and not is_admin:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Only the item owner or an administrator can approve, reject, or mark a booking as returned",
                )
            if target_status in ("approved", "rejected") and current_status != "pending":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Cannot transition from '{current_status}' to '{target_status}'",
                )
            if target_status == "returned" and current_status != "approved":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Only an approved booking can be marked as returned",
                )
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported status transition to '{target_status}'",
            )

        booking.status = target_status
        if target_status == "approved":
            item.is_available = False
        elif target_status == "returned":
            session.flush()
            item.is_available = not bool(
                session.scalar(
                    select(Booking.id)
                    .where(Booking.item_id == item.id, Booking.status == "approved")
                    .limit(1)
                )
            )

        # Tell the other side of the deal what happened.
        title = item.title
        if target_status == "cancelled":
            notify(session, item.owner_id, "booking_cancelled",
                   f"{booking.borrower.name} cancelled the request for “{title}”", "/bookings")
        elif target_status == "approved":
            notify(session, booking.borrower_id, "booking_approved",
                   f"Your request for “{title}” was approved. Pick it up on {booking.start_date:%d.%m}", "/bookings")
        elif target_status == "rejected":
            notify(session, booking.borrower_id, "booking_rejected",
                   f"Your request for “{title}” was declined", "/bookings")
        elif target_status == "returned":
            notify(session, booking.borrower_id, "booking_returned",
                   f"“{title}” is marked as returned. Leave a review for {item.owner.name}", "/bookings")
        return booking
