from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select

from app.models import Booking, Favorite, Item, Review, User

WEEKS = 8


def _week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())


class StatsService:
    @staticmethod
    def admin_overview(session) -> dict:
        today = date.today()
        count = lambda q: session.scalar(q) or 0  # noqa: E731

        by_status = dict(session.execute(select(Booking.status, func.count(Booking.id)).group_by(Booking.status)).all())
        for status in ("pending", "approved", "rejected", "returned", "cancelled"):
            by_status.setdefault(status, 0)
        decided = by_status["approved"] + by_status["returned"] + by_status["rejected"]
        approval_rate = round((by_status["approved"] + by_status["returned"]) / decided, 3) if decided else 0.0

        categories = session.execute(
            select(Item.category, func.count(Item.id)).group_by(Item.category).order_by(func.count(Item.id).desc())
        ).all()

        # Bookings created per week for the last WEEKS weeks. Grouped in Python so the
        # same code works on PostgreSQL and SQLite (no dialect-specific date_trunc).
        first_week = _week_start(today) - timedelta(weeks=WEEKS - 1)
        since = datetime.combine(first_week, datetime.min.time(), tzinfo=timezone.utc)
        weeks = {first_week + timedelta(weeks=i): 0 for i in range(WEEKS)}
        for created in session.scalars(select(Booking.created_at).where(Booking.created_at >= since.replace(tzinfo=None))):
            week = _week_start(created.date())
            if week in weeks:
                weeks[week] += 1

        completed = func.count(Booking.id).label("completed")
        top = session.execute(
            select(User.id, User.name, completed)
            .join(Item, Item.owner_id == User.id)
            .join(Booking, Booking.item_id == Item.id)
            .where(Booking.status == "returned")
            .group_by(User.id, User.name)
            .order_by(completed.desc(), User.id)
            .limit(5)
        ).all()
        top_lenders = [
            {"id": uid, "name": name, "completed_loans": n, "rating": session.get(User, uid).rating}
            for uid, name, n in top
        ]

        return {
            "users": count(select(func.count(User.id))),
            "active_users": count(select(func.count(User.id)).where(User.is_active.is_(True))),
            "items": count(select(func.count(Item.id))),
            "available_items": count(select(func.count(Item.id)).where(Item.is_available.is_(True))),
            "bookings": sum(by_status.values()),
            "overdue": count(select(func.count(Booking.id)).where(Booking.status == "approved", Booking.end_date < today)),
            "reviews": count(select(func.count(Review.id))),
            "average_rating": round(float(session.scalar(select(func.avg(Review.rating))) or 0), 2),
            "approval_rate": approval_rate,
            "bookings_by_status": by_status,
            "items_by_category": [{"key": k, "count": n} for k, n in categories],
            "bookings_per_week": [{"key": w.isoformat(), "count": n} for w, n in weeks.items()],
            "top_lenders": top_lenders,
        }

    @staticmethod
    def my_stats(session, user: User) -> dict:
        today = date.today()
        count = lambda q: session.scalar(q) or 0  # noqa: E731
        as_owner = select(func.count(Booking.id)).join(Item).where(Item.owner_id == user.id)
        as_borrower = select(func.count(Booking.id)).where(Booking.borrower_id == user.id)
        return {
            "items_listed": count(select(func.count(Item.id)).where(Item.owner_id == user.id)),
            "times_lent": count(as_owner.where(Booking.status == "returned")),
            "times_borrowed": count(as_borrower.where(Booking.status == "returned")),
            "active_loans": count(as_borrower.where(Booking.status == "approved")),
            "pending_requests": count(as_owner.where(Booking.status == "pending")),
            "overdue": count(as_borrower.where(Booking.status == "approved", Booking.end_date < today)),
            "favorites": count(select(func.count(Favorite.item_id)).where(Favorite.user_id == user.id)),
            "rating": user.rating,
            "reviews_count": user.reviews_count,
        }
