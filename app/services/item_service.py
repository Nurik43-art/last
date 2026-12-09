import base64
import binascii
import re
from datetime import date

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select

from app.models import Booking, Favorite, Item, ItemImage, Review, User
from app.services.common import get_record, write_operation

MAX_IMAGE_BYTES = 1024 * 1024  # 1 MB after decoding; the browser shrinks photos to ~150 KB first
DATA_URL_RE = re.compile(r"^data:(image/(?:jpeg|png|webp));base64,([A-Za-z0-9+/=\s]+)$")
# Check the real file signature, not just the declared MIME type.
MAGIC_BYTES = {
    "image/jpeg": lambda b: b[:3] == b"\xff\xd8\xff",
    "image/png": lambda b: b[:8] == b"\x89PNG\r\n\x1a\n",
    "image/webp": lambda b: b[:4] == b"RIFF" and b[8:12] == b"WEBP",
}


def _ensure_can_manage(item: Item, current_user: User, action: str) -> None:
    if item.owner_id != current_user.id and current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Only the item owner or an administrator can {action} this listing",
        )


class ItemService:
    @staticmethod
    def _filtered(category=None, available_only=False, max_deposit=None, search=None, owner_id=None):
        query = select(Item)
        if owner_id is not None:
            query = query.where(Item.owner_id == owner_id)
        if category:
            query = query.where(Item.category == category)
        if available_only:
            query = query.where(Item.is_available.is_(True))
        if max_deposit is not None:
            query = query.where(Item.deposit_kzt <= max_deposit)
        if search:
            query = query.where(
                or_(
                    func.lower(Item.title).contains(search.lower(), autoescape=True),
                    func.lower(Item.description).contains(search.lower(), autoescape=True),
                )
            )
        return query

    @staticmethod
    def list_items(session, category=None, available_only=False, max_deposit=None, search=None,
                   owner_id=None, sort=None, limit=None, offset=0):
        """Return (items, total). `total` ignores limit/offset so the UI can paginate."""
        query = ItemService._filtered(category, available_only, max_deposit, search, owner_id)
        total = session.scalar(select(func.count()).select_from(query.subquery())) or 0

        if sort == "newest":
            query = query.order_by(Item.created_at.desc(), Item.id.desc())
        elif sort == "deposit_asc":
            query = query.order_by(Item.deposit_kzt.asc(), Item.id)
        elif sort == "deposit_desc":
            query = query.order_by(Item.deposit_kzt.desc(), Item.id)
        elif sort == "rating":
            owner_rating = (
                select(Item.owner_id.label("owner_id"), func.avg(Review.rating).label("avg"))
                .select_from(Review).join(Booking).join(Item)
                .group_by(Item.owner_id)
                .subquery()
            )
            query = query.outerjoin(owner_rating, owner_rating.c.owner_id == Item.owner_id).order_by(
                func.coalesce(owner_rating.c.avg, 0).desc(), Item.id
            )
        elif sort == "popular":
            popularity = (
                select(Booking.item_id.label("item_id"), func.count(Booking.id).label("n"))
                .group_by(Booking.item_id)
                .subquery()
            )
            query = query.outerjoin(popularity, popularity.c.item_id == Item.id).order_by(
                func.coalesce(popularity.c.n, 0).desc(), Item.id
            )
        else:  # "oldest" and the historical default: by id
            query = query.order_by(Item.id)

        if offset:
            query = query.offset(offset)
        if limit:
            query = query.limit(limit)
        return list(session.scalars(query)), total

    @staticmethod
    def get_item(session, item_id: int):
        return get_record(session, Item, item_id)

    @staticmethod
    @write_operation
    def create_item(session, payload, current_user: User):
        item = Item(**payload.model_dump(), owner_id=current_user.id)
        session.add(item)
        session.flush()
        return item

    @staticmethod
    @write_operation
    def update_item(session, item_id: int, payload, current_user: User):
        item = get_record(session, Item, item_id, lock=True)
        _ensure_can_manage(item, current_user, "update")
        data = payload.model_dump(exclude_unset=True)
        if data.get("is_available") is True and session.scalar(
            select(Booking.id).where(Booking.item_id == item_id, Booking.status == "approved").limit(1)
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot mark item as available while it has an active approved booking",
            )
        for key, value in data.items():
            setattr(item, key, value)
        return item

    @staticmethod
    @write_operation
    def delete_item(session, item_id: int, current_user: User):
        item = get_record(session, Item, item_id, lock=True)
        _ensure_can_manage(item, current_user, "delete")
        if session.scalar(select(Booking.id).where(Booking.item_id == item_id).limit(1)):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Cannot delete item with booking history",
            )
        session.delete(item)

    # ---------- photos ----------
    @staticmethod
    def decode_image(data_url: str):
        match = DATA_URL_RE.match(data_url.strip())
        if not match:
            raise HTTPException(422, "Send the photo as a data URL: data:image/jpeg|png|webp;base64,...")
        mime_type, encoded = match.groups()
        try:
            raw = base64.b64decode(re.sub(r"\s", "", encoded), validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(422, "The photo is not valid base64")
        if len(raw) > MAX_IMAGE_BYTES:
            raise HTTPException(413, "The photo is larger than 1 MB")
        if not MAGIC_BYTES[mime_type](raw):
            raise HTTPException(422, f"The file content is not a real {mime_type.split('/')[1].upper()} image")
        return mime_type, raw

    @staticmethod
    @write_operation
    def set_image(session, item_id: int, data_url: str, current_user: User):
        item = get_record(session, Item, item_id, lock=True)
        _ensure_can_manage(item, current_user, "change the photo of")
        mime_type, raw = ItemService.decode_image(data_url)
        image = session.get(ItemImage, item_id)
        if image is None:
            session.add(ItemImage(item_id=item_id, mime_type=mime_type, data=raw))
        else:
            image.mime_type = mime_type
            image.data = raw
            image.updated_at = func.now()
        session.flush()
        session.expire(item)
        return item

    @staticmethod
    @write_operation
    def delete_image(session, item_id: int, current_user: User):
        item = get_record(session, Item, item_id, lock=True)
        _ensure_can_manage(item, current_user, "change the photo of")
        image = session.get(ItemImage, item_id)
        if image is None:
            raise HTTPException(404, "This item has no photo")
        session.delete(image)

    @staticmethod
    def get_image(session, item_id: int) -> ItemImage:
        image = session.get(ItemImage, item_id)
        if image is None:
            raise HTTPException(404, "This item has no photo")
        return image

    # ---------- availability calendar ----------
    @staticmethod
    def busy_periods(session, item_id: int):
        """Dates already taken by pending or approved bookings, from today on."""
        get_record(session, Item, item_id)
        return list(
            session.execute(
                select(Booking.start_date, Booking.end_date, Booking.status)
                .where(
                    Booking.item_id == item_id,
                    Booking.status.in_(("pending", "approved")),
                    Booking.end_date >= date.today(),
                )
                .order_by(Booking.start_date)
            ).mappings()
        )

    # ---------- favorites ----------
    @staticmethod
    @write_operation
    def add_favorite(session, item_id: int, current_user: User):
        get_record(session, Item, item_id)
        if session.get(Favorite, (current_user.id, item_id)) is None:
            session.add(Favorite(user_id=current_user.id, item_id=item_id))

    @staticmethod
    @write_operation
    def remove_favorite(session, item_id: int, current_user: User):
        favorite = session.get(Favorite, (current_user.id, item_id))
        if favorite is not None:
            session.delete(favorite)

    @staticmethod
    def list_favorites(session, current_user: User):
        return list(
            session.scalars(
                select(Item).join(Favorite, Favorite.item_id == Item.id)
                .where(Favorite.user_id == current_user.id)
                .order_by(Favorite.created_at.desc(), Item.id.desc())
            )
        )
