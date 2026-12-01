"""Negative format/integrity cases for the offline validator; no application imports."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import validate_knowledge_data as check
from jsonschema import Draft202012Validator, FormatChecker


class KnowledgeValidationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        source = self.root / "source.json"; source.write_text('{}')
        self.document = {"metadata": {"schema_version": "2.0", "source_path": "source.json",
            "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "node_count": 1, "edge_count": 0, "source_count": 1},
            "nodes": [{"id": "n", "type": "Ingredient", "name": "Fixture", "aliases": [], "source_ids": ["s"], "attributes": {}}],
            "edges": [], "sources": [{"id": "s", "references": [], "resolution_status": "unresolved"}]}
        for name in ("socket", "create_connection"):
            guard = patch.object(socket, name, side_effect=AssertionError("network forbidden"))
            guard.start(); self.addCleanup(guard.stop)

    def test_strict_json_rejects_duplicate_keys_and_nonfinite_values(self):
        path = self.root / "invalid.json"
        for contents in ['{"id":"one","id":"two"}', '{"score":NaN}', '{"score":Infinity}']:
            path.write_text(contents)
            with self.assertRaises(ValueError): check.read_json(path)

    def test_semantic_validation_catches_counts_missing_references_and_duplicate_edges(self):
        self.assertEqual(check.semantic_errors(self.document, self.root), [])
        document = deepcopy(self.document)
        document["edges"] = [{"id": "e1", "source": "n", "target": "missing", "relation": "HAS_FUNCTION", "source_ids": ["unknown"]},
                             {"id": "e2", "source": "n", "target": "missing", "relation": "HAS_FUNCTION", "source_ids": []}]
        errors = check.semantic_errors(document, self.root)
        self.assertTrue(any("edge_count" in error for error in errors))
        self.assertTrue(any("endpoint missing" in error for error in errors))
        self.assertTrue(any("source reference missing" in error for error in errors))
        self.assertTrue(any("duplicate semantic edge" in error for error in errors))

    def test_provenance_drift_and_credentialed_source_urls_are_rejected(self):
        self.document["metadata"]["source_sha256"] = "0" * 64
        self.document["sources"][0].update(resolution_status="linked", references=[{"url": "https://user:secret@example.invalid/source", "title": "Fixture"}])
        errors = check.semantic_errors(self.document, self.root)
        self.assertIn("source provenance hash changed", errors)
        self.assertIn("unsafe source URL: s", errors)
        self.assertNotIn("secret", json.dumps(errors))

    def test_standard_schema_rejects_bad_dates_missing_attributes_and_false_source_resolution(self):
        schema, _ = check.read_json(check.SCHEMA)
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, format_checker=FormatChecker())
        self.assertFalse(list(validator.iter_errors(self.document)))
        bad = deepcopy(self.document); bad["nodes"][0]["reviewed_at"] = "2026-02-30"
        self.assertTrue(list(validator.iter_errors(bad)))
        bad = deepcopy(self.document); del bad["nodes"][0]["attributes"]
        self.assertTrue(list(validator.iter_errors(bad)))
        bad = deepcopy(self.document); bad["sources"][0]["resolution_status"] = "linked"
        self.assertTrue(list(validator.iter_errors(bad)))


if __name__ == "__main__":
    unittest.main()
