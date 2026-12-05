"""Fault injection only: no environment, network, server or model access."""
import sys
import socket
import unittest
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from psycopg import OperationalError, ProgrammingError
from psycopg.pq import TransactionStatus as Status
from database.postgres import connection as module

class FakeConnection:
    def __init__(self):
        self.closed = False
        self.info = SimpleNamespace(transaction_status=Status.IDLE)
        self._autocommit = False
        self.rollback_error = None
        self.commit_error = None
        self.restore_error = None
        self.rollbacks = 0
        self.commits = 0
        self.statements = []
    @property
    def autocommit(self): return self._autocommit
    @autocommit.setter
    def autocommit(self, value):
        if self.info.transaction_status != Status.IDLE:
            raise ProgrammingError("can't change 'autocommit' now: connection in transaction status ACTIVE")
        if self.restore_error and not value: raise self.restore_error
        self._autocommit = value
    def execute(self, sql, **kwargs):
        self.statements.append(sql)
        if not self.autocommit:
            self.info.transaction_status = Status.INTRANS
    def commit(self):
        self.commits += 1
        if self.commit_error: raise self.commit_error
        self.info.transaction_status = Status.IDLE
    def rollback(self):
        self.rollbacks += 1
        if self.rollback_error: raise self.rollback_error
        self.info.transaction_status = Status.IDLE
    def close(self): self.closed = True

class CleanupTests(unittest.TestCase):
    def setUp(self):
        # No observability setup/export in isolated transaction tests.
        metrics = patch.object(module, '_record_stage')
        self.record_stage = metrics.start()
        self.addCleanup(metrics.stop)
        self.conn = FakeConnection()
        self.borrow_count = 0
        @contextmanager
        def borrow():
            self.borrow_count += 1
            yield self.conn
        self.pool = patch.object(module, '_connection_pool', return_value=SimpleNamespace(connection=borrow))
        self.pool.start()
        self.addCleanup(self.pool.stop)
    def fail(self, status, *, rollback_error=None, autocommit=False):
        original = OperationalError('synthetic interrupted SQL')
        self.conn.rollback_error = rollback_error
        with self.assertRaises(OperationalError) as caught:
            with module.postgres_connection(autocommit=autocommit):
                self.conn.info.transaction_status = status
                raise original
        self.assertIs(caught.exception, original)
        self.assertEqual(self.borrow_count, 1)  # No replay.
        return original
    def test_active_connection_preserves_original_error(self):
        self.fail(Status.ACTIVE, rollback_error=OperationalError('another command is already in progress'))
        self.assertTrue(self.conn.closed)
        self.assertEqual(self.conn.rollbacks, 0)
    def test_unknown_connection_is_discarded(self):
        self.fail(Status.UNKNOWN)
        self.assertTrue(self.conn.closed)
        self.assertEqual(self.conn.rollbacks, 0)
    def test_rollback_failure_does_not_mask_query_error(self):
        self.fail(Status.INERROR, rollback_error=OperationalError('synthetic rollback failed'))
        self.assertTrue(self.conn.closed)
    def test_ordinary_error_rolls_back_and_restores_mode(self):
        self.fail(Status.INERROR, autocommit=True)
        self.assertFalse(self.conn.closed)
        self.assertFalse(self.conn.autocommit)
        self.assertEqual(self.conn.rollbacks, 1)
    def test_restore_failure_does_not_mask_query_error(self):
        self.conn.restore_error = ProgrammingError('synthetic restoration failure')
        self.fail(Status.INERROR, autocommit=True)
        self.assertTrue(self.conn.closed)
    def test_closed_connection_preserves_original_error(self):
        original = OperationalError('synthetic closed connection')
        with self.assertRaises(OperationalError) as caught:
            with module.postgres_connection():
                self.conn.close()
                raise original
        self.assertIs(caught.exception, original)
        self.assertEqual(self.conn.rollbacks, 0)
    def test_commit_failure_is_not_replayed(self):
        original = OperationalError('synthetic lost commit acknowledgement')
        self.conn.commit_error = original
        with self.assertRaises(OperationalError) as caught:
            with module.postgres_connection():
                self.conn.info.transaction_status = Status.ACTIVE
        self.assertIs(caught.exception, original)
        self.assertTrue(self.conn.closed)
        self.assertEqual(self.conn.commits, 1)
        self.assertEqual(self.borrow_count, 1)
    def test_success_commits_and_restores_autocommit(self):
        with module.postgres_connection(autocommit=True):
            self.assertTrue(self.conn.autocommit)
        self.assertFalse(self.conn.autocommit)
        self.assertEqual(self.conn.commits, 1)
    def test_cancellation_is_not_masked(self):
        original = KeyboardInterrupt()
        with self.assertRaises(KeyboardInterrupt) as caught:
            with module.postgres_connection():
                self.conn.info.transaction_status = Status.ACTIVE
                self.conn.rollback_error = OperationalError('synthetic rollback failure')
                raise original
        self.assertIs(caught.exception, original)
        self.assertTrue(self.conn.closed)

    def test_failed_body_records_error_without_false_commit_stage(self):
        self.fail(Status.ACTIVE)
        stages = [(call.args[0], call.args[2]) for call in self.record_stage.call_args_list]
        self.assertEqual(stages, [('pool_acquire', 'success'), ('body', 'error')])

    def test_pool_timeout_is_recorded_and_not_retried(self):
        original = OperationalError('synthetic pool timeout')
        with patch.object(module, '_connection_pool', side_effect=original) as pool:
            with self.assertRaises(OperationalError) as caught:
                with module.postgres_connection():
                    self.fail('body must not run')
        self.assertIs(caught.exception, original)
        self.assertEqual(pool.call_count, 1)
        self.assertEqual([(c.args[0], c.args[2]) for c in self.record_stage.call_args_list],
                         [('pool_acquire', 'error')])

    def test_commit_failure_is_distinguished_from_body_failure(self):
        self.conn.commit_error = OperationalError('synthetic acknowledgement failure')
        with self.assertRaises(OperationalError):
            with module.postgres_connection():
                pass
        self.assertEqual([(c.args[0], c.args[2]) for c in self.record_stage.call_args_list],
                         [('pool_acquire', 'success'), ('body', 'success'), ('commit', 'error')])

if __name__ == '__main__':
    import signal
    signal.signal(signal.SIGALRM, lambda *args: (_ for _ in ()).throw(TimeoutError('offline test deadline')))
    signal.alarm(10)
    with patch.object(socket.socket, 'connect', side_effect=AssertionError('network forbidden')), patch.object(socket, 'create_connection', side_effect=AssertionError('network forbidden')):
        unittest.main()
