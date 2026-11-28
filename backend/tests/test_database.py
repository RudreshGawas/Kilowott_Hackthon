from app.database import engine_connect_args


def test_supabase_connections_require_tls():
    args = engine_connect_args(
        "postgresql+asyncpg://postgres.ref:password@db.ref.supabase.co:5432/postgres"
    )
    assert args == {"ssl": "require"}


def test_supabase_transaction_pooler_disables_statement_cache():
    args = engine_connect_args(
        "postgresql+asyncpg://postgres.ref:password@aws-0-region.pooler.supabase.com:6543/postgres"
    )
    assert args == {"ssl": "require", "statement_cache_size": 0}


def test_local_sqlite_does_not_add_postgres_options():
    assert engine_connect_args("sqlite+aiosqlite:///./crm.db") == {}
