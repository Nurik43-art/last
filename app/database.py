import os

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()


def normalize_database_url(url: str) -> str:
    """Make hosting-provider connection strings usable by SQLAlchemy + psycopg 3.

    Render, Railway, Neon, Supabase and Heroku hand out URLs such as
    ``postgres://...`` or ``postgresql://...``. Without an explicit driver
    SQLAlchemy would try to import psycopg2, which is not installed, so the
    deployed app crashed on start-up. We rewrite them to ``postgresql+psycopg://``.
    """
    url = url.strip()
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


_raw_url = os.environ.get("DATABASE_URL")
if not _raw_url:
    raise RuntimeError("Set DATABASE_URL in the environment or .env")
DATABASE_URL = normalize_database_url(_raw_url)

engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=300)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    with SessionLocal() as session:
        yield session
