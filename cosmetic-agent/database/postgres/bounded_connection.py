"""Bound libpq socket waits on Mac/Linux without worker threads or SQL replay.

The application pins psycopg 3.3.5. Use its Python selector waiter, which sends
READY_NONE on each polling interval, so the deadline also covers silent sockets.
Server-side statement_timeout alone cannot bound a lost network connection.
"""
from __future__ import annotations

import time
from psycopg import Connection, OperationalError, waiting


class PostgresIOTimeout(OperationalError):
    """The client stopped waiting; a write/commit outcome may be unknown."""


def _before_deadline(gen, deadline):
    try:
        state = next(gen)
        while True:
            if time.monotonic() >= deadline:
                raise PostgresIOTimeout("PostgreSQL socket wait deadline exceeded")
            ready = yield state
            if time.monotonic() >= deadline:
                raise PostgresIOTimeout("PostgreSQL socket wait deadline exceeded")
            state = gen.send(ready)
    except StopIteration as done:
        return done.value


class BoundedConnection(Connection):
    """Same psycopg connection/pool, with a deadline for each wire operation."""

    io_timeout_seconds = 8.0

    def wait(self, gen, interval=0.1):
        guarded = _before_deadline(gen, time.monotonic() + self.io_timeout_seconds)
        try:
            return waiting.wait_selector(
                guarded, self.pgconn.socket,
                interval=min(0.1, max(0.001, interval or 0.1)),
            )
        except (PostgresIOTimeout, KeyboardInterrupt):
            # Close on the SAME thread. No unbounded cancellation/rollback on a
            # dead socket, no timer thread touching libpq, no replay of writes.
            self.close()
            raise
        finally:
            guarded.close()
            gen.close()
