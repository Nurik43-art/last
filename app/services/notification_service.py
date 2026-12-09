from sqlalchemy import func, select, update

from app.models import Notification, User
from app.services.common import get_record, write_operation
from fastapi import HTTPException, status


def notify(session, user_id: int, kind: str, message: str, link: str = "") -> None:
    """Queue a notification inside the caller's transaction.

    It is committed together with the booking/review/message that caused it,
    so a failed operation never leaves a notification about something that did not happen.
    """
    session.add(Notification(user_id=user_id, kind=kind, message=message[:300], link=link[:200]))


class NotificationService:
    @staticmethod
    def list_for(session, current_user: User, unread_only: bool = False, limit: int = 30):
        query = (
            select(Notification)
            .where(Notification.user_id == current_user.id)
            .order_by(Notification.id.desc())
            .limit(limit)
        )
        if unread_only:
            query = query.where(Notification.is_read.is_(False))
        return list(session.scalars(query))

    @staticmethod
    def unread_count(session, current_user: User) -> int:
        return session.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == current_user.id, Notification.is_read.is_(False)
            )
        ) or 0

    @staticmethod
    @write_operation
    def mark_read(session, notification_id: int, current_user: User):
        notification = get_record(session, Notification, notification_id)
        if notification.user_id != current_user.id:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "This notification belongs to another user")
        notification.is_read = True
        return notification

    @staticmethod
    @write_operation
    def mark_all_read(session, current_user: User) -> int:
        result = session.execute(
            update(Notification)
            .where(Notification.user_id == current_user.id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        return result.rowcount or 0
