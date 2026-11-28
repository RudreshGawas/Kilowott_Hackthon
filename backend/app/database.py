from collections.abc import AsyncGenerator
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings


def engine_connect_args(database_url: str) -> dict[str, object]:
    url = make_url(database_url)
    host = url.host or ""
    if "supabase" not in host:
        return {}

    connect_args: dict[str, object] = {"ssl": "require"}
    if "pooler.supabase.com" in host and url.port == 6543:
        connect_args["statement_cache_size"] = 0
    return connect_args


engine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    connect_args=engine_connect_args(settings.database_url),
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with SessionLocal() as session:
        yield session


async def init_db() -> None:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

