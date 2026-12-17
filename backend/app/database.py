"""PostgreSQL connection and session management for FA-IQM."""
import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

load_dotenv(Path(__file__).resolve().parents[1] / '.env')
Base = declarative_base()


@lru_cache(maxsize=1)
def get_engine():
    value = os.getenv('DATABASE_URL')
    if not value:
        raise RuntimeError('Set DATABASE_URL in backend/.env before starting FA-IQM.')
    url = make_url(value)
    if url.drivername in ('postgres', 'postgresql'):
        url = url.set(drivername='postgresql+psycopg')
    if url.drivername != 'postgresql+psycopg':
        raise RuntimeError('DATABASE_URL must use PostgreSQL (postgresql+psycopg).')
    return create_engine(url, pool_pre_ping=True)


def SessionLocal():
    return sessionmaker(autocommit=False, autoflush=False, bind=get_engine())()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
