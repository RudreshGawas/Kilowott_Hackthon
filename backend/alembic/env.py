from logging.config import fileConfig
import sys
import os

from sqlalchemy import engine_from_config
from sqlalchemy import pool

from alembic import context

sys.path.append(os.path.dirname(os.path.dirname(__file__)))

from app.database import Base
from app.config import settings
from app.models import (
    Store,
    User,
    Customer,
    Order,
    OrderItem,
    Communication,
    SyncEvent,
    AgentRun,
    Segment,
    CustomerEmail,
    SyncState,
    DeadLetter,
)

target_metadata = Base.metadata

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

def get_database_url():
    return settings.database_url

def run_migrations_offline() -> None:
    url = get_database_url()
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    from app.database import normalize_database_url, engine_connect_args
    from sqlalchemy.ext.asyncio import create_async_engine

    url = normalize_database_url(get_database_url())
    connectable = create_async_engine(
        url,
        connect_args=engine_connect_args(url),
        poolclass=pool.NullPool,
    )

    async def run_migrations():
        async with connectable.connect() as connection:
            await connection.run_sync(do_run_migrations)

    import asyncio
    asyncio.run(run_migrations())


def do_run_migrations(connection):
    context.configure(
        connection=connection, target_metadata=target_metadata
    )

    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()