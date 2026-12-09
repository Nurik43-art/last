from typing import List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import User
from app.schemas.item import (
    BusyPeriod, ItemCategory, ItemCreate, ItemImageUpload, ItemResponse, ItemSort, ItemUpdate,
)
from app.services.item_service import ItemService

router = APIRouter(prefix="/items", tags=["Items"])
favorites_router = APIRouter(tags=["Favorites"])


@router.get("", response_model=List[ItemResponse])
def get_items(
    response: Response,
    category: Optional[ItemCategory] = None,
    available_only: bool = False,
    max_deposit: Optional[float] = Query(None, ge=0),
    search: Optional[str] = None,
    owner_id: Optional[int] = Query(None, gt=0, description="Only items listed by this user"),
    sort: Optional[ItemSort] = Query(None, description="newest, oldest, deposit_asc, deposit_desc, rating, popular"),
    limit: Optional[int] = Query(None, ge=1, le=100, description="Page size; omit for all items"),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_db),
):
    """The total number of matches (before limit/offset) is returned in the X-Total-Count header."""
    items, total = ItemService.list_items(
        session, category, available_only, max_deposit, search, owner_id, sort, limit, offset
    )
    response.headers["X-Total-Count"] = str(total)
    return items


@router.get("/{item_id}", response_model=ItemResponse)
def get_item(item_id: int, session: Session = Depends(get_db)):
    return ItemService.get_item(session, item_id)


@router.post("", response_model=ItemResponse, status_code=status.HTTP_201_CREATED)
def create_item(
    payload: ItemCreate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return ItemService.create_item(session, payload, current_user)


@router.patch("/{item_id}", response_model=ItemResponse)
def update_item(
    item_id: int,
    payload: ItemUpdate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    return ItemService.update_item(session, item_id, payload, current_user)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(
    item_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    ItemService.delete_item(session, item_id, current_user)


# ---------- photo ----------
@router.put("/{item_id}/image", response_model=ItemResponse, tags=["Photos"])
def upload_item_image(
    item_id: int,
    payload: ItemImageUpload,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    """Owner or admin uploads a JPEG/PNG/WebP photo (≤ 1 MB) as a base64 data URL."""
    return ItemService.set_image(session, item_id, payload.data_url, current_user)


@router.delete("/{item_id}/image", status_code=status.HTTP_204_NO_CONTENT, tags=["Photos"])
def delete_item_image(
    item_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    ItemService.delete_image(session, item_id, current_user)


@router.get(
    "/{item_id}/image",
    response_class=Response,
    tags=["Photos"],
    responses={200: {"content": {"image/jpeg": {}, "image/png": {}, "image/webp": {}}}},
)
def get_item_image(item_id: int, session: Session = Depends(get_db)):
    image = ItemService.get_image(session, item_id)
    return Response(
        content=image.data,
        media_type=image.mime_type,
        headers={
            # The URL carries ?v=<updated_at>, so a new upload gets a new URL and caching is safe.
            "Cache-Control": "public, max-age=604800, immutable",
            "X-Content-Type-Options": "nosniff",
        },
    )


# ---------- availability calendar ----------
@router.get("/{item_id}/availability", response_model=List[BusyPeriod])
def get_item_availability(item_id: int, session: Session = Depends(get_db)):
    """Date ranges already requested or booked, so the calendar can grey them out."""
    return ItemService.busy_periods(session, item_id)


# ---------- favorites ----------
@router.put("/{item_id}/favorite", status_code=status.HTTP_204_NO_CONTENT, tags=["Favorites"])
def add_favorite(
    item_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    """Idempotent: saving an item twice keeps one favorite."""
    ItemService.add_favorite(session, item_id, current_user)


@router.delete("/{item_id}/favorite", status_code=status.HTTP_204_NO_CONTENT, tags=["Favorites"])
def remove_favorite(
    item_id: int,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_db),
):
    ItemService.remove_favorite(session, item_id, current_user)


@favorites_router.get("/favorites", response_model=List[ItemResponse])
def list_favorites(current_user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    return ItemService.list_favorites(session, current_user)
