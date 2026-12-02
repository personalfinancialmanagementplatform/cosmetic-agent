"""Offline rendering contracts; the disposable CI rehearsal tests actual Cypher."""
from copy import deepcopy
import importlib.util
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import render_reviewed_patch_cypher as renderer
import recover_reviewed_knowledge_patch as recovery


def fixture():
    data = {
        "patch_id": "render-fixture", "review_status": "approved", "reviewed_by": "synthetic-reviewer",
        "reviewed_at": "2026-12-01",
        "sources": [{"id": "s", "title": "Synthetic", "url": "https://example.test/source"}],
        "nodes": [{"id": "new", "type": "SkinConcern", "name": "New fixture", "source_ids": ["s"]}],
        "existing_node_references": [{"id": "existing", "type": "CareNeed",
                                      "expected_properties": {"name": "Existing", "review_status": "verified"}}],
        "edges": [{"id": "e", "source": "new", "target": "existing", "relation": "RELEVANT_TO_CARE",
                   "source_ids": ["s"], "evidence_status": "verified", "evidence_reference": "Synthetic",
                   "source_locator": "Synthetic section"}],
    }
    rows = [{"kind": "node", "labels": ["BlinkKGv1", "CareNeed"], "element_id": "e0",
             "record": {"id": "existing", "name": "Existing", "review_status": "verified",
                        "description": 'Keep exact quotes " and \\ and 中文'}}]
    return data, recovery.make_receipt(data, "127.0.0.1", "neo4j", port=17687, scheme="bolt"), rows


class RenderTests(unittest.TestCase):
    def setUp(self):
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("network forbidden"))
            guard.start()
            self.addCleanup(guard.stop)

    def test_new_only_guard_and_full_reference_images_are_retained(self):
        data, receipt, rows = fixture()
        before = deepcopy((data, receipt, rows))
        scripts = renderer.render_bundle(data, receipt, rows)
        self.assertEqual((data, receipt, rows), before)
        self.assertEqual(set(scripts), {"apply", "rollback", "inspect"})
        self.assertIn(renderer.literal(rows[0]["record"]), scripts["apply"])
        self.assertIn("properties(n) = ref.properties", scripts["apply"])
        self.assertIn("COUNT { MATCH (n) WHERE n.id = ref.id OR n.kg_id = ref.id } = 1", scripts["apply"])
        self.assertIn("exact_count_guard", scripts["apply"])
        self.assertNotIn("SET ref", scripts["apply"])
        self.assertNotIn("MERGE", scripts["apply"])
        self.assertIn("CASE WHEN ready", scripts["apply"])
        self.assertIn("DELETE r", scripts["rollback"])
        self.assertIn("DELETE n", scripts["rollback"])
        self.assertNotIn("DETACH", scripts["rollback"])
        self.assertIn("AND NOT r IN", scripts["rollback"])
        self.assertIn("properties(actual.entity) = expected.properties", scripts["rollback"])
        self.assertNotIn("CREATE", scripts["inspect"])
        self.assertNotIn("DELETE", scripts["inspect"])

    def test_rejects_tampered_receipt_flattening_errors_and_bad_exports(self):
        for case in ("receipt", "missing", "duplicate", "truncated", "null", "nested", "node-collision", "edge-collision"):
            with self.subTest(case=case):
                data, receipt, rows = fixture()
                if case == "receipt": receipt["nodes"][0]["properties"]["name"] = "tampered"
                if case == "missing": rows[0]["record"]["id"] = "different"
                if case == "duplicate": rows += deepcopy(rows)
                if case == "truncated": rows *= 2001
                if case == "null": rows[0]["record"]["unknown"] = None
                if case == "nested": rows[0]["record"]["attributes"] = {"unsafe": True}
                if case == "node-collision": rows.append({"kind": "node", "labels": ["BlinkKGv1", "SkinConcern"], "record": {"id": "new"}})
                if case == "edge-collision": rows.append({"kind": "edge", "labels": [], "record": {"id": "e", "source": "new", "target": "existing", "relation": "RELEVANT_TO_CARE"}})
                with self.assertRaises(ValueError): renderer.render_bundle(data, receipt, rows)

    def test_literal_escapes_data_and_rejects_executable_property_names(self):
        payload = '"}) DELETE n //\n\\'
        self.assertEqual(renderer.literal(payload), '"\\"}) DELETE n //\\n\\\\"')
        with self.assertRaises(ValueError): renderer.literal({"x`) DELETE n //": 1})
        with self.assertRaises(ValueError): renderer.literal(float("nan"))
        with self.assertRaises(ValueError): renderer.property_map({"value": ["x", 1]})

    def test_all_ci_fixture_shapes_satisfy_writer_contract_offline(self):
        path = Path(__file__).with_name("rehearse_knowledge_patch_recovery.py")
        spec = importlib.util.spec_from_file_location("rehearsal_fixture_contract", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        cases = [(suffix, "mixed") for suffix in (
            "committed", "modified", "foreign-edge", "rendered-committed", "rendered-atomic-error",
            "rendered-reference-drift", "rendered-foreign-edge")]
        cases += [("rendered-edges-only", "edges-only"), ("rendered-nodes-only", "nodes-only")]
        for suffix, shape in cases:
            with self.subTest(suffix=suffix, shape=shape):
                data = module.synthetic_patch(suffix, shape=shape)
                renderer.writer.validate(data)
                incident = {edge[field] for edge in data["edges"] for field in ("source", "target")}
                self.assertTrue({ref["id"] for ref in data["existing_node_references"]} <= incident)
                if shape == "nodes-only":
                    self.assertEqual(data["existing_node_references"], [])
                    self.assertEqual(data["edges"], [])
                elif shape == "edges-only":
                    self.assertEqual(data["nodes"], [])
        with self.assertRaises(ValueError): module.synthetic_patch("invalid", shape="typo")


if __name__ == "__main__":
    unittest.main()
