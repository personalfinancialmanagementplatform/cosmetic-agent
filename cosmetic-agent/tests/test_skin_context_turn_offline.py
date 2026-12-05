"""Request isolation checks with a fake store; no DB, model or environment file."""
import importlib.util
from pathlib import Path
import signal
import socket
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
from core.turn_data import with_turn_data


class TurnSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.reads = []
        self.rows = [{'issue': 'dryness', 'severity': 'high', 'note': '清爽，預算500元以下'}]
        def query(*, user_id):
            self.reads.append(user_id)
            return self.rows
        fake = SimpleNamespace(postgres_skin_record_store=SimpleNamespace(query=query))
        with patch.dict(sys.modules, {'database.postgres.repositories.skin_record': fake}):
            spec = importlib.util.spec_from_file_location('skin_bridge_fixture', BACKEND/'tools/a2a/skin_product_bridge.py')
            self.bridge = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.bridge)

    def test_reuse_preserves_evidence_and_does_not_share_mutable_results(self):
        @with_turn_data
        def turn():
            first = self.bridge.get_skin_context('owner-a')
            first['concern_hints'].clear()
            first['raw']['records'].clear()
            second = self.bridge.get_skin_context('owner-a')
            self.assertEqual(second['concern_hints'], ['保濕'])
            self.assertEqual(second['budget_max_hint'], 500)
            self.assertEqual(second['preference_hints'], ['清爽'])
            self.assertIn('dryness_high_severity', second['risk_flags'])
            self.assertEqual(len(second['raw']['records']), 1)
        turn()
        self.assertEqual(self.reads, ['owner-a'])

    def test_new_turn_and_other_owner_read_fresh_data(self):
        @with_turn_data
        def turn():
            a = self.bridge.get_skin_context('owner-a')
            self.bridge.get_skin_context('owner-b')
            return a
        self.assertEqual(turn()['concern_hints'], ['保濕'])
        self.rows = [{'issue': 'acne', 'note': ''}]
        self.assertEqual(turn()['concern_hints'], ['抗痘'])
        self.assertEqual(self.reads, ['owner-a', 'owner-b', 'owner-a', 'owner-b'])

    def test_outside_turn_does_not_keep_cached_data(self):
        self.bridge.get_skin_context('owner-a')
        self.bridge.get_skin_context('owner-a')
        self.assertEqual(len(self.reads), 2)

    def test_failed_turn_clears_context(self):
        @with_turn_data
        def fail():
            self.bridge.get_skin_context('owner-a')
            raise ValueError('synthetic turn failure')
        with self.assertRaises(ValueError):
            fail()
        self.bridge.get_skin_context('owner-a')
        self.assertEqual(len(self.reads), 2)


if __name__ == '__main__':
    signal.signal(signal.SIGALRM, lambda *_: (_ for _ in ()).throw(TimeoutError('offline deadline')))
    signal.alarm(10)
    with patch.object(socket.socket, 'connect', side_effect=AssertionError('network forbidden')), patch.object(socket, 'create_connection', side_effect=AssertionError('network forbidden')):
        unittest.main()
