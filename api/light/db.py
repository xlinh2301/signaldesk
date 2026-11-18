"""Database factory kept explicit for serverless request handlers."""

from sqlalchemy import Engine, create_engine
from sqlalchemy.pool import NullPool
from fastapi import HTTPException, status


def _is_vercel_runtime() -> bool:
    """Return whether this process is running in a Vercel deployment."""
    import os

    return os.environ.get("VERCEL") == "1" or os.environ.get("VERCEL_ENV") in {
        "preview",
        "production",
    }


def normalize_database_url(database_url: str) -> str:
    """Convert Vercel-compatible PostgreSQL URLs to the psycopg dialect."""
    if database_url.startswith("postgresql+psycopg://"):
        return database_url
    if database_url.startswith("postgresql://"):
        return f"postgresql+psycopg://{database_url.removeprefix('postgresql://')}"
    raise ValueError("DATABASE_URL must use a PostgreSQL URL")


def create_engine_for_url(database_url: str) -> Engine:
    """Create an engine without connecting or running schema operations."""
    return create_engine(normalize_database_url(database_url), poolclass=NullPool)


def get_database_url() -> str:
    """Retrieve the configured database URL with a Vercel safety boundary."""
    import os

    database_url = os.environ.get("DATABASE_URL", "").strip()
    if _is_vercel_runtime():
        if not database_url:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Database is not configured for Vercel",
            )
        if not database_url.startswith(("postgresql://", "postgresql+psycopg://")):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Vercel requires PostgreSQL DATABASE_URL",
            )

    return database_url or "sqlite:///:memory:"


def get_engine() -> Engine:
    """Get or instantiate engine based on DATABASE_URL."""
    url = get_database_url()
    if url.startswith("sqlite"):
        from sqlalchemy.pool import StaticPool

        return create_engine(url, connect_args={"check_same_thread": False}, poolclass=StaticPool)
    return create_engine_for_url(url)


def get_db():
    """FastAPI dependency that yields an isolated DB session."""
    from sqlalchemy.orm import sessionmaker

    engine = get_engine()
    session_factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = session_factory()
    try:
        yield session
    finally:
        session.close()
