"""Synchronous DB session for RQ worker tasks."""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

# Worker uses sync driver (psycopg2) since RQ is synchronous
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://tp_user:tp_pass@postgres:5432/tp_db")
# Convert asyncpg URL to sync
DATABASE_URL = DATABASE_URL.replace("postgresql+asyncpg://", "postgresql://")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(bind=engine)


def get_session() -> Session:
    return SessionLocal()
