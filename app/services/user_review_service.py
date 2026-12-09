from fastapi import HTTPException, status
from sqlalchemy import func, select

from app.models import Booking, Item, Review, User
from app.security import hash_password
from app.services.common import get_record, write_operation
from app.services.notification_service import notify


class UserReviewService:
    @staticmethod
    def list_users(session):
        return list(session.scalars(select(User).order_by(User.id)))

    @staticmethod
    def get_user(session, user_id: int, current_user: User):
        if current_user.role != "admin" and current_user.id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only access your own user profile",
            )
        return get_record(session, User, user_id)

    @staticmethod
    @write_operation
    def create_user(session, payload):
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
        data = payload.model_dump(exclude={"password"})
        data["email"] = normalized_email
        data["password_hash"] = hash_password(payload.password)
        user = User(**data)
        session.add(user)
        session.flush()
        return user

    @staticmethod
    @write_operation
    def update_user(session, user_id: int, payload, current_user: User):
        is_admin = current_user.role == "admin"
        if not is_admin and current_user.id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only update your own profile",
            )

        data = payload.model_dump(exclude_unset=True)
        if not is_admin and ("role" in data or "is_active" in data):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can modify user role or active status",
            )
        if current_user.id == user_id and data.get("is_active") is False:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot deactivate their own account",
            )
        if is_admin and current_user.id == user_id and data.get("role", "admin") != "admin":
            # Bug fix: an admin could demote themselves and leave the system without administrators.
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot remove their own admin role",
            )

        user = get_record(session, User, user_id, lock=True)
        if "email" in data:
            normalized_email = str(data["email"]).lower()
            existing_id = session.scalar(
                select(User.id).where(User.email == normalized_email, User.id != user_id)
            )
            if existing_id is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A user with this email already exists",
                )
            data["email"] = normalized_email
        if "password" in data:
            data["password_hash"] = hash_password(data.pop("password"))
        for key, value in data.items():
            setattr(user, key, value)
        return user

    @staticmethod
    @write_operation
    def delete_user(session, user_id: int, current_user: User):
        if current_user.role != "admin":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only administrators can delete users",
            )
        if current_user.id == user_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot delete their own account",
            )
        user = get_record(session, User, user_id, lock=True)
        has_items = session.scalar(select(Item.id).where(Item.owner_id == user_id).limit(1))
        has_bookings = session.scalar(select(Booking.id).where(Booking.borrower_id == user_id).limit(1))
        if has_items or has_bookings:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot delete user with existing items or bookings",
            )
        session.delete(user)

    @staticmethod
    @write_operation
    def create_review(session, payload, current_user: User):
        booking = get_record(session, Booking, payload.booking_id)
        item = get_record(session, Item, booking.item_id, lock=True)
        session.refresh(booking)
        if booking.borrower_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only the borrower of this booking can leave a review",
            )
        if booking.status != "returned":
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Reviews can only be submitted after the item is returned",
            )
        if session.scalar(select(Review.id).where(Review.booking_id == booking.id)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A review for this booking already exists",
            )
        review = Review(**payload.model_dump())
        session.add(review)
        item.condition = payload.condition_on_return
        session.flush()
        notify(
            session, item.owner_id, "review_received",
            f"{current_user.name} rated “{item.title}” {payload.rating}/5",
            f"/items/{item.id}",
        )
        return review

    @staticmethod
    def list_item_reviews(session, item_id: int):
        get_record(session, Item, item_id)
        return list(
            session.scalars(
                select(Review)
                .join(Booking)
                .where(Booking.item_id == item_id)
                .order_by(Review.id)
            )
        )

    @staticmethod
    def public_profile(session, user_id: int) -> dict:
        user = get_record(session, User, user_id)
        if not user.is_active:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"User with ID {user_id} not found")
        items_count = session.scalar(select(func.count(Item.id)).where(Item.owner_id == user_id)) or 0
        completed = session.scalar(
            select(func.count(Booking.id)).join(Item).where(Item.owner_id == user_id, Booking.status == "returned")
        ) or 0
        return {
            "id": user.id,
            "name": user.name,
            "rating": user.rating,
            "reviews_count": user.reviews_count,
            "items_count": items_count,
            "completed_loans": completed,
        }

    @staticmethod
    def reviews_about_user(session, user_id: int):
        """Reviews left on any item this user lends: the basis of the lender rating."""
        get_record(session, User, user_id)
        return list(
            session.scalars(
                select(Review).join(Booking).join(Item).where(Item.owner_id == user_id).order_by(Review.id.desc())
            )
        )
