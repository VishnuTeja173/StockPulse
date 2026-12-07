"""Compatibility shim: the database setup lives in app.db.session."""
from app.db.session import Base, DATABASE_URL, SessionLocal, engine, get_db  # noqa: F401
