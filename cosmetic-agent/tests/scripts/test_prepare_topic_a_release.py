"""Bounded offline release preparation tests; no services or model imports."""
from copy import deepcopy
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[2] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import prepare_topic_a_release as release


class PrepareTopicAReleaseTests(unittest.TestCase):
    def setUp(self):
        self.inputs, self.hashes = release.load_inputs()
        missing = {r['node_id'] for r in self.inputs['review']['missing_baseline_reference_reviews']}
        self.rows = []
        for n in self.inputs['baseline']['nodes']:
            if n['id'] in missing:
                continue
            labels = ['BlinkKGv1', release.writer.ALLOWED_TYPES.get(n['type'], n['type'])]
            self.rows.append({'kind':'node', 'element_id':'fixture:'+n['id'], 'labels':labels, 'record':deepcopy(n)})
        self.socket_block = patch.object(socket, 'socket', side_effect=AssertionError('network forbidden'))
        self.connect_block = patch.object(socket, 'create_connection', side_effect=AssertionError('network forbidden'))
        self.socket_block.start(); self.connect_block.start()
        self.addCleanup(self.socket_block.stop); self.addCleanup(self.connect_block.stop)

    def build(self, rows=None, inputs=None, hashes=None):
        return release.build_release(rows or self.rows, inputs or self.inputs, hashes or self.hashes,
                                     host='fixture.databases.neo4j.io')

    def test_six_batches_preserve_existing_and_scope_pending_references(self):
        original = deepcopy(self.rows)
        patches, receipts, report, projected = self.build()
        self.assertEqual(self.rows, original)
        self.assertEqual((report['new_node_count'],report['new_edge_count']), (42,52))
        self.assertEqual([len(p['nodes']) for p in patches], [11,9,9,6,4,3])
        self.assertEqual([len(p['edges']) for p in patches], [0,23,11,10,5,3])
        for p,r in zip(patches,receipts):
            self.assertLessEqual(len(p['sources']),20)
            release.recovery.validate_receipt(r)
            self.assertFalse(p['clinical_approval'])
            for n in p['nodes']:
                self.assertEqual(n['review_scope'],'general-education')
                self.assertNotIn('knowledge_patch_id',n)
        for i,node in projected['original_nodes'].items():
            self.assertEqual(projected['nodes'][i],node)
        for p in patches:
            for ref in p['existing_node_references']:
                if ref['id'] in {'need_hydration','need_uv_protection','drug_active_tretinoin'}:
                    self.assertEqual(ref['expected_properties']['review_status'],'needs-review')
                    self.assertEqual(ref['reference_review']['scope'],'patch-reference-only')
        sources={s['id'] for p in patches for s in p['sources']}
        self.assertNotIn('aad-acne-treatment',sources)
        self.assertIn('aad-acne-skin-care-tips-2026',sources)
        edge=next(e for p in patches for e in p['edges'] if e['id']=='topic-a-open-comedones-caution-no-picking')
        self.assertIn('aad-acne-signs-symptoms-2026',edge['source_ids'])

    def test_rejects_hash_drift_and_b_owned_additions(self):
        bad=deepcopy(self.hashes);bad['baseline']='0'*64
        with self.assertRaisesRegex(ValueError,'hash drift'):self.build(hashes=bad)
        bad=deepcopy(self.inputs);bad['candidate']['proposed_nodes'][0]['owner']='B'
        with self.assertRaisesRegex(ValueError,'not A-owned'):self.build(inputs=bad)
        bad=deepcopy(self.inputs);bad['ownership']['node_owners']['concern_acne_vulgaris']='B'
        with self.assertRaisesRegex(ValueError,'eleven missing A-owned'):self.build(inputs=bad)

    def test_rejects_missing_full_identity_duplicate_and_unreviewed_endpoint(self):
        bad=deepcopy(self.rows);bad[0].pop('element_id')
        with self.assertRaisesRegex(ValueError,'full-properties export'):self.build(rows=bad)
        bad=deepcopy(self.rows);bad.append(deepcopy(bad[0]))
        with self.assertRaisesRegex(ValueError,'unique element IDs'):self.build(rows=bad)
        bad=deepcopy(self.inputs)
        bad['review']['pending_reference_reviews']=[r for r in bad['review']['pending_reference_reviews'] if r['node_id']!='need_hydration']
        with self.assertRaisesRegex(ValueError,'pending reference lacks'):self.build(inputs=bad)


if __name__=='__main__':unittest.main()
