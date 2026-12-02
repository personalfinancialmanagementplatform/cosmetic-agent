"""Synthetic full-size readback contracts; all network and model access blocked."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import hashlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'scripts'))
import verify_topic_a_release as verifier


def fixture():
    inputs, hashes = verifier.preparation.load_inputs()
    missing = {r['node_id'] for r in inputs['review']['missing_baseline_reference_reviews']}
    existing_ids = set(inputs['candidate']['existing_node_ids']) - missing
    rows = []
    for n in inputs['baseline']['nodes']:
        if n['id'] not in existing_ids:
            continue
        rows.append({'kind': 'node', 'element_id': 'original:' + n['id'],
                     'labels': ['BlinkKGv1', verifier.writer.ALLOWED_TYPES[n['type']]],
                     'record': {key: deepcopy(value) for key, value in n.items() if value is not None}})
    for i in range(49 - len(rows)):
        rows.append({'kind': 'node', 'element_id': f'original:padding:{i}',
                     'labels': ['BlinkKGv1', 'SkinConcern'],
                     'record': {'id': f'padding-{i}', 'type': 'SkinConcern', 'name': 'Synthetic baseline',
                                'owner': 'B', 'note': 'unrelated-private-fixture-must-not-leak'}})
    ids = [row['record']['id'] for row in rows]
    for i in range(63):
        rows.append({'kind': 'edge', 'element_id': f'original:edge:{i}', 'labels': [],
                     'record': {'id': f'original-edge-{i}', 'source': ids[i % 49],
                                'target': ids[(i % 49 + 1 + i // 49) % 49],
                                'relation': 'FIXTURE_ORIGINAL', 'note': 'retain-exact-original'}})
    patches, receipts, _, _ = verifier.preparation.build_release(
        rows, inputs, hashes, host='synthetic.databases.neo4j.io')
    after = deepcopy(rows)
    for receipt in receipts:
        for node in receipt['nodes']:
            after.append({'kind': 'node', 'element_id': 'synthetic:new-node:' + node['id'],
                          'labels': deepcopy(node['labels']), 'record': deepcopy(node['properties'])})
        for edge in receipt['edges']:
            after.append({'kind': 'edge', 'element_id': 'synthetic:new-edge:' + edge['id'],
                          'labels': [], 'record': deepcopy(edge['properties'])})
    return rows, after, patches, receipts


class VerifyTopicAReleaseTests(unittest.TestCase):
    def setUp(self):
        for name in ('socket', 'create_connection'):
            guard = patch.object(socket, name, side_effect=AssertionError('network forbidden'))
            guard.start()
            self.addCleanup(guard.stop)
        self.before, self.after, self.patches, self.receipts = fixture()

    def verify(self, *, before=None, after=None, patches=None, receipts=None):
        return verifier.verify_release(
            self.before if before is None else before, self.after if after is None else after,
            self.patches if patches is None else patches, self.receipts if receipts is None else receipts,
            after_provenance='synthetic-projection')

    def test_exact_release_preserves_originals_and_passes_actual_public_reader_without_claiming_production(self):
        report = self.verify()
        self.assertEqual((report['new_nodes_verified'], report['new_edges_verified']), (42, 52))
        self.assertEqual((report['original_nodes_preserved'], report['original_edges_preserved']), (49, 63))
        self.assertEqual((report['total_nodes'], report['total_edges']), (91, 115))
        self.assertTrue(report['public_reader_contract_verified'])
        self.assertFalse(report['production_import_complete'])
        self.assertFalse(report['model_accuracy_verified'])
        self.assertFalse(report['live_application_verified'])
        self.assertEqual(report['scoped_reference_ids'], ['drug_active_tretinoin', 'need_hydration', 'need_uv_protection'])
        self.assertEqual([b['new_edges'] for b in report['batches']], [0, 23, 11, 10, 5, 3])
        self.assertTrue(all(c['relation_counts'] and c['neighbor_type_counts'] for c in report['centers']))
        self.assertNotIn('unrelated-private-fixture-must-not-leak', json.dumps(report))
        self.assertNotIn('properties', report)
        self.assertNotIn('description', json.dumps(report))

    def test_original_deletion_modification_identity_or_direction_drift_is_rejected(self):
        for change in ('node-property', 'node-label', 'element-id', 'node-deleted', 'edge-property', 'edge-direction'):
            after = deepcopy(self.after)
            if change == 'node-property': after[0]['record']['unexpected'] = 'teammate edit'
            if change == 'node-label': after[0]['labels'].append('LaterLabel')
            if change == 'element-id': after[0]['element_id'] = 'recreated-identical-node'
            if change == 'node-deleted': after.pop(0)
            if change == 'edge-property': after[49]['record']['note'] = 'changed'
            if change == 'edge-direction':
                record = after[49]['record']
                record['source'], record['target'] = record['target'], record['source']
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(after=after)

    def test_new_properties_labels_sources_or_counts_cannot_silently_pass(self):
        for change in ('source-url', 'label', 'duplicate', 'orphan', 'unexpected-node', 'unexpected-edge', 'missing-edge'):
            after = deepcopy(self.after)
            if change == 'source-url': after[112]['record']['evidence_urls'][0] = 'https://example.test/wrong'
            if change == 'label': after[112]['labels'].append('ChangedLabel')
            if change == 'duplicate': after.append(deepcopy(after[-1]))
            if change == 'orphan': after[-1]['record']['target'] = 'missing-endpoint'
            if change == 'unexpected-node':
                after.append({'kind': 'node', 'element_id': 'outside-batch', 'labels': ['BlinkKGv1', 'Symptom'],
                              'record': {'id': 'outside-batch', 'name': 'Unexpected'}})
            if change == 'unexpected-edge':
                after.append({'kind': 'edge', 'element_id': 'outside-edge', 'labels': [],
                              'record': {'id': 'outside-edge', 'source': 'need_hydration',
                                         'target': 'need_uv_protection', 'relation': 'UNEXPECTED'}})
            if change == 'missing-edge': after.pop()
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.verify(after=after)
        receipts = deepcopy(self.receipts)
        receipts[0]['nodes'][0]['properties']['name'] = 'tampered'
        with self.assertRaises(ValueError):
            self.verify(receipts=receipts)

    def test_cli_is_offline_unattested_by_default_and_refuses_output_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            for filename, data in [('before.json', self.before), ('after.json', self.after)]:
                (directory / filename).write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            for package, data, receipt in zip(verifier.PACKAGES, self.patches, self.receipts):
                (directory / f'{package}.patch.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
                (directory / f'{package}.recovery.json').write_text(json.dumps(receipt, ensure_ascii=False), encoding='utf-8')
            manifest = {
                'input_sha256': {'export': hashlib.sha256((directory / 'before.json').read_bytes()).hexdigest()},
                'target': self.receipts[0]['target'], 'new_node_count': 42, 'new_edge_count': 52,
                'batches': [{'work_package': package, 'patch_sha256': receipt['patch_sha256']}
                            for package, receipt in zip(verifier.PACKAGES, self.receipts)],
            }
            (directory / 'release-report.json').write_text(json.dumps(manifest), encoding='utf-8')
            output = directory / 'report.json'
            args = [str(directory / 'before.json'), str(directory / 'after.json'), str(directory), '--output', str(output)]
            with redirect_stdout(io.StringIO()):
                self.assertEqual(verifier.main(args), 0)
            report = json.loads(output.read_text())
            self.assertEqual(report['after_provenance'], 'unattested')
            self.assertFalse(report['production_import_complete'])
            original = output.read_bytes()
            with self.assertRaises(FileExistsError):
                verifier.main(args)
            self.assertEqual(output.read_bytes(), original)
            manifest['input_sha256']['export'] = '0' * 64
            (directory / 'release-report.json').write_text(json.dumps(manifest), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'release manifest'):
                verifier.main(args[:-1] + [str(directory / 'should-not-exist.json')])
            self.assertFalse((directory / 'should-not-exist.json').exists())


if __name__ == '__main__':
    unittest.main()
