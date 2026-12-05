"""Small, explicit PostgreSQL connection boundary.

Existing Neo4j-backed services are not switched by importing this module.
Callers must opt in by using ``postgres_connection``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import os
import atexit
import time
from threading import Lock
from typing import Any

_pool = None
_pool_lock = Lock()


def close_postgres_pool() -> None:
    global _pool
    with _pool_lock:
        pool, _pool = _pool, None
    if pool is not None:
        pool.close(timeout=5)


def _check_connection(connection):
    """Probe before handing a connection to business code, never during replay."""
    original_mode = connection.autocommit
    original_timeout = connection.io_timeout_seconds
    connection.io_timeout_seconds = 2.0
    try:
        connection.autocommit = True
        connection.execute("")
    except BaseException:
        connection.close()
        raise
    finally:
        connection.io_timeout_seconds = original_timeout
        if not connection.closed:
            connection.autocommit = original_mode


def _connection_pool():
    """Lazy process-local pool; never connects just because a module is imported."""
    global _pool
    with _pool_lock:
        if _pool is None:
            from psycopg.rows import dict_row
            from psycopg_pool import ConnectionPool
            from database.postgres.bounded_connection import BoundedConnection

            _pool = ConnectionPool(
                conninfo=_database_url(),
                connection_class=BoundedConnection,
                check=_check_connection,
                kwargs={
                    "connect_timeout": 5, "autocommit": False, "row_factory": dict_row,
                    "keepalives": 1, "keepalives_idle": 30,
                    "keepalives_interval": 10, "keepalives_count": 3,
                },
                min_size=0,
                max_size=max(1, min(int(os.getenv("POSTGRES_POOL_MAX_SIZE", "4")), 32)),
                timeout=5,
                max_waiting=32,
                max_idle=60,
                reconnect_timeout=10,
                open=False,
            )
            _pool.open(wait=False)
        return _pool


atexit.register(close_postgres_pool)



class PostgresConfigurationError(RuntimeError):
    """Raised when the relational database is not configured."""


def _database_url() -> str:
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url:
        raise PostgresConfigurationError("DATABASE_URL 尚未設定")
    if not database_url.startswith(("postgresql://", "postgres://")):
        raise PostgresConfigurationError("DATABASE_URL 必須是 PostgreSQL 連線字串")
    return database_url


def _restore_autocommit(connection: Any, original: bool) -> None:
    """Restore settings only after a transaction has actually ended."""
    if connection.closed:
        return
    from psycopg import OperationalError
    from psycopg.pq import TransactionStatus

    if connection.info.transaction_status != TransactionStatus.IDLE:
        raise OperationalError("PostgreSQL connection did not return to idle")
    if connection.autocommit != original:
        connection.autocommit = original


def _record_stage(stage: str, started: float, status: str) -> None:
    """Fixed labels only; never record SQL, parameters or connection strings."""
    try:
        from core.observability import observe_pipeline_stage

        observe_pipeline_stage("postgres", stage, started, status=status)
    except Exception:
        # A metrics/exporter failure cannot change transaction behavior.
        pass


@contextmanager
def _timed_stage(stage: str):
    started = time.perf_counter()
    status = "success"
    try:
        yield
    except BaseException:
        status = "error"
        raise
    finally:
        _record_stage(stage, started, status)


@contextmanager
def _borrow_connection():
    started = time.perf_counter()
    acquired = False
    try:
        with _connection_pool().connection() as connection:
            acquired = True
            _record_stage("pool_acquire", started, "success")
            yield connection
    except BaseException:
        if not acquired:
            _record_stage("pool_acquire", started, "error")
        raise


@contextmanager
def postgres_connection(*, autocommit: bool = False) -> Iterator[Any]:
    """Borrow briefly, preserving explicit commit/rollback callers.

    Failed network operations may leave libpq ACTIVE even after rollback fails.
    Discard those connections instead of resetting settings or masking the
    original error. Never replay a transaction whose commit may have succeeded.
    """
    from psycopg.pq import TransactionStatus

    with _borrow_connection() as connection:
        original_autocommit = connection.autocommit
        try:
            if connection.autocommit != autocommit:
                connection.autocommit = autocommit
            # Includes caller-side SQL/fetch and Python work; not pure server time.
            with _timed_stage("body"):
                if not autocommit:
                    # Neon uses transaction pooling: SET LOCAL stays with this
                    # transaction, unlike session SET or unsupported startup options.
                    connection.execute(
                        "SET LOCAL statement_timeout = '5s'; SET LOCAL lock_timeout = '2s'",
                        prepare=False,
                    )
                # Autocommit reads retain their semantics and are still bounded
                # by BoundedConnection's client deadline (no session SET leakage).
                yield connection
            with _timed_stage("commit"):
                connection.commit()
            _restore_autocommit(connection, original_autocommit)
        except BaseException:
            try:
                if not connection.closed:
                    status = connection.info.transaction_status
                    if status in (TransactionStatus.ACTIVE, TransactionStatus.UNKNOWN):
                        connection.close()
                    else:
                        connection.rollback()
                        _restore_autocommit(connection, original_autocommit)
            except Exception:
                # A cleanup error must not replace the query/commit/cancellation
                # error. The pool replaces closed connections on return.
                connection.close()
            raise


def check_postgres_connection() -> dict[str, Any]:
    """Return non-sensitive connectivity metadata for diagnostics."""

    with postgres_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    current_user AS database_user,
                    current_database() AS database_name,
                    (
                        SELECT COUNT(*)
                        FROM information_schema.tables
                        WHERE table_schema = 'public'
                    ) AS public_tables
                """
            )
            result = cursor.fetchone()
    return dict(result)


def postgres_jsonb(value: Any) -> Any:
    """Wrap a value for PostgreSQL JSONB only when database access is used."""
    try:
        from psycopg.types.json import Jsonb
    except ModuleNotFoundError as exc:
        raise RuntimeError("PostgreSQL access requires the optional psycopg package") from exc
    return Jsonb(value)
