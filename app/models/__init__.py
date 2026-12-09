from typing import Optional
from datetime import date, datetime
from decimal import Decimal
import sqlalchemy as sa
from sqlalchemy import CheckConstraint, ForeignKey, String, Numeric, Date, DateTime, Boolean, LargeBinary, UniqueConstraint, func, select
from sqlalchemy.orm import Mapped, mapped_column, relationship, object_session
from app.database import Base

CONDITIONS = "'new','like_new','good','fair'"
ROLES = "'user','admin'"


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("student_id ~ '^[0-9]{9}$'", name="ck_student_digits").ddl_if(dialect="postgresql"),
        CheckConstraint("length(name) BETWEEN 2 AND 60", name="ck_user_name"),
        CheckConstraint("length(student_id) = 9", name="ck_student_length"),
        CheckConstraint("email = lower(email)", name="ck_email_lower"),
        CheckConstraint(f"role IN ({ROLES})", name="ck_user_role"),
        CheckConstraint("length(password_hash) > 0", name="ck_password_hash_nonempty"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    email: Mapped[str] = mapped_column(String(320), unique=True)
    student_id: Mapped[str] = mapped_column(String(9), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(20), default="user", server_default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=sa.true())
    items: Mapped[list["Item"]] = relationship(back_populates="owner", passive_deletes="all")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="borrower", passive_deletes="all")

    def _rating_stats(self):
        session = object_session(self)
        return session.execute(select(func.avg(Review.rating), func.count(Review.id)).join(Booking).join(Item).where(Item.owner_id == self.id)).one()
    @property
    def rating(self):
        average, _ = self._rating_stats()
        return round(float(average or 0), 2)
    @property
    def reviews_count(self):
        return self._rating_stats()[1]

class Item(Base):
    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("deposit_kzt BETWEEN 0 AND 100000", name="ck_deposit"),
        CheckConstraint("length(title) BETWEEN 3 AND 100", name="ck_item_title"),
        CheckConstraint("length(description) BETWEEN 10 AND 500", name="ck_item_description"),
        CheckConstraint("category IN ('textbooks','electronics','calculators','musical_instruments','sports')", name="ck_category"),
        CheckConstraint(f"condition IN ({CONDITIONS})", name="ck_item_condition"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(String(500))
    category: Mapped[str] = mapped_column(String(30))
    condition: Mapped[str] = mapped_column(String(20))
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    deposit_kzt: Mapped[Decimal] = mapped_column(Numeric(12,2), default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    owner: Mapped[User] = relationship(back_populates="items")
    bookings: Mapped[list["Booking"]] = relationship(back_populates="item", passive_deletes="all")
    image: Mapped[Optional["ItemImage"]] = relationship(back_populates="item", uselist=False, cascade="all, delete-orphan", lazy="select")

    @property
    def image_url(self):
        """Relative URL of the photo; the version query busts browser caches after a re-upload."""
        session = object_session(self)
        updated = session.scalar(select(ItemImage.updated_at).where(ItemImage.item_id == self.id)) if session else None
        if updated is None:
            return None
        return f"/items/{self.id}/image?v={int(updated.timestamp())}"
    @property
    def favorites_count(self):
        session = object_session(self)
        return session.scalar(select(func.count(Favorite.user_id)).where(Favorite.item_id == self.id)) or 0

    # Read-only fields used by the frontend so it does not need admin-only /users calls.
    @property
    def owner_name(self):
        return self.owner.name
    @property
    def owner_rating(self):
        return self.owner.rating
    @property
    def owner_reviews_count(self):
        return self.owner.reviews_count

class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("end_date - start_date <= 14", name="ck_booking_duration").ddl_if(dialect="postgresql"),
        CheckConstraint("end_date >= start_date", name="ck_booking_dates"),
        CheckConstraint("status IN ('pending','approved','rejected','returned','cancelled')", name="ck_booking_status"),
        CheckConstraint("length(purpose) BETWEEN 5 AND 250", name="ck_booking_purpose"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="RESTRICT"), index=True)
    borrower_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending", index=True)
    purpose: Mapped[str] = mapped_column(String(250))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    item: Mapped[Item] = relationship(back_populates="bookings")
    borrower: Mapped[User] = relationship(back_populates="bookings")
    review: Mapped[Optional["Review"]] = relationship(back_populates="booking", passive_deletes="all", uselist=False)

    @property
    def item_title(self):
        return self.item.title
    @property
    def item_owner_id(self):
        return self.item.owner_id
    @property
    def item_owner_name(self):
        return self.item.owner.name
    @property
    def borrower_name(self):
        return self.borrower.name
    @property
    def has_review(self):
        return self.review is not None
    @property
    def is_overdue(self):
        """Approved, but the return date has already passed."""
        return self.status == "approved" and self.end_date < date.today()
    @property
    def days_left(self):
        """Days until the item must be returned (negative when overdue)."""
        if self.status != "approved":
            return None
        return (self.end_date - date.today()).days
    @property
    def messages_count(self):
        session = object_session(self)
        return session.scalar(select(func.count(Message.id)).where(Message.booking_id == self.id)) or 0

class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_review_rating"),
        CheckConstraint("length(comment) BETWEEN 5 AND 400", name="ck_review_comment"),
        CheckConstraint(f"condition_on_return IN ({CONDITIONS})", name="ck_return_condition"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="RESTRICT"), unique=True)
    rating: Mapped[int]
    comment: Mapped[str] = mapped_column(String(400))
    condition_on_return: Mapped[str] = mapped_column(String(20))
    booking: Mapped[Booking] = relationship(back_populates="review")
    @property
    def item_id(self):
        return self.booking.item_id
    @property
    def reviewer_id(self):
        return self.booking.borrower_id
    @property
    def reviewer_name(self):
        return self.booking.borrower.name


class ItemImage(Base):
    """One photo per item, stored in PostgreSQL (free hosting has no persistent disk)."""
    __tablename__ = "item_images"
    __table_args__ = (
        CheckConstraint("mime_type IN ('image/jpeg','image/png','image/webp')", name="ck_image_mime"),
    )
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), primary_key=True)
    mime_type: Mapped[str] = mapped_column(String(20))
    data: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    item: Mapped[Item] = relationship(back_populates="image")


class Favorite(Base):
    __tablename__ = "favorites"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), primary_key=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Message(Base):
    """Chat message between the borrower and the owner inside one booking."""
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint("length(body) BETWEEN 1 AND 1000", name="ck_message_body"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id", ondelete="CASCADE"), index=True)
    sender_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    sender: Mapped[User] = relationship()

    @property
    def sender_name(self):
        return self.sender.name


NOTIFICATION_KINDS = "'booking_requested','booking_approved','booking_rejected','booking_cancelled','booking_returned','review_received','new_message'"


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(f"kind IN ({NOTIFICATION_KINDS})", name="ck_notification_kind"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(30))
    message: Mapped[str] = mapped_column(String(300))
    link: Mapped[str] = mapped_column(String(200), default="", server_default="")
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default=sa.false())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
