from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user, require_admin
from app.models import User
from app.schemas.social import AdminStats, MyStats
from app.services.stats_service import StatsService

router = APIRouter(prefix="/stats", tags=["Statistics"])


@router.get("/overview", response_model=AdminStats)
def admin_overview(_: User = Depends(require_admin), session: Session = Depends(get_db)):
    """Platform dashboard for administrators."""
    return StatsService.admin_overview(session)


@router.get("/me", response_model=MyStats)
def my_stats(current_user: User = Depends(get_current_user), session: Session = Depends(get_db)):
    return StatsService.my_stats(session, current_user)
