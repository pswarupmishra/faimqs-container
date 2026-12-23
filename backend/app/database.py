"""PostgreSQL connection and session management for FA-IQM."""
from functools import lru_cache
from pathlib import Path

from fastapi import Request
from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv(Path(__file__).resolve().parents[1] / '.env')
Base = declarative_base()


@lru_cache(maxsize=1)
def get_engine():
    from .database_settings import configured_url
    url = configured_url()
    return create_engine(url, pool_pre_ping=True)


def SessionLocal():
    return sessionmaker(autocommit=False, autoflush=False, bind=get_engine())()


def get_db(request: Request):
    from .location_access import restrict_session
    db = SessionLocal()
    try:
        restrict_session(db, getattr(request.state, "sites", None))
        yield db
    finally:
        db.close()
