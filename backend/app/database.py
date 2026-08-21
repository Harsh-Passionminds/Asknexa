from __future__ import annotations

"""AskNexa database setup and session management."""

from collections.abc import AsyncGenerator

from sqlalchemy import event
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from pathlib import Path
from app.config import get_settings

from pathlib import Path

settings = get_settings()
# DATABASE_URL = f"sqlite+aiosqlite:///{settings.db_path}"
BASE_DIR = Path(__file__).resolve().parent.parent.parent # project/data/database.db 
DATABASE_PATH = BASE_DIR / "data" / "asknexa.db"
DATABASE_URL = f"sqlite+aiosqlite:///{DATABASE_PATH}" 
# DATABASE_URL = f"sqlite:///{DATABASE_PATH}"


engine = create_async_engine(
    DATABASE_URL,
    echo=False,
    connect_args={"timeout": 30},
)
AsyncSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


@event.listens_for(engine.sync_engine, "connect")
def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
    """Enable WAL and busy timeout to reduce 'database is locked' errors under concurrent use."""
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=30000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.close()


class Base(DeclarativeBase):
    """AskNexa SQLAlchemy declarative base."""


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async database session for FastAPI dependency injection."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def init_db() -> None:
    """Create AskNexa database tables if they do not exist."""
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.chroma_dir.mkdir(parents=True, exist_ok=True)
    settings.presentation_dir.mkdir(parents=True, exist_ok=True)

    async with engine.begin() as conn:
        from sqlalchemy import text

        await conn.execute(text("PRAGMA journal_mode=WAL"))
        await conn.execute(text("PRAGMA busy_timeout=30000"))
        await conn.run_sync(Base.metadata.create_all)

    from app.db_migrations import run_migrations

    await run_migrations(engine)
