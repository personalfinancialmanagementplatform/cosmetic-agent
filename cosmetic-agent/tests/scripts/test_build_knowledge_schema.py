"""Schema/catalog contract tests; stdlib build, no sockets, env or application import."""
import importlib.util
import json
from pathlib import Path
import socket
import sys
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/build_knowledge_schema.py"
SPEC = importlib.util.spec_from_file_location("knowledge_schema_builder", SCRIPT)
BUILD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(BUILD)


class KnowledgeSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with patch.object(socket, "socket", side_effect=AssertionError("network forbidden")), \
             patch.object(socket, "create_connection", side_effect=AssertionError("network forbidden")), \
             patch.dict(sys.modules, {"dotenv": None, "neo4j": None, "torch": None, "app": None}):
            cls.schema, cls.catalog = BUILD.build()

    def test_full_catalog_and_runtime_allowlists_remain_distinct(self):
        self.assertEqual(len(self.catalog["node_types"]), 18)
        self.assertEqual(len(self.catalog["relations"]), 28)
        self.assertEqual(set(self.catalog["relations"]) - set(self.catalog["allowlists"]["pipeline_relations"]), {"MAY_CAUSE", "SUPPORT_WITH"})
        self.assertEqual(len(self.catalog["allowlists"]["cloud_relations"]), 8)
        self.assertEqual(len(self.catalog["allowlists"]["patch_relations"]), 7)
        self.assertFalse(self.catalog["relations"]["RELATED_CONCERN"]["endpoint_pairs_are_validation_whitelist"])
        self.assertIsNotNone(self.catalog["relations"]["RELATED_CONCERN"]["dynamic_labels"])

    def test_actual_css_cascade_and_explicit_frontend_type_labels_are_recorded(self):
        drug = self.catalog["node_types"]["DrugActiveIngredient"]["frontend_colors"]
        self.assertEqual(drug["outer_colors"], ["#fff4eb", "#efc9ab"])
        self.assertEqual(drug["legend_color"], "#efc9ab")
        self.assertGreaterEqual(len(drug["matched_selectors_in_cascade_order"]), 2)
        for kind, label in (("IngredientCategory", "成分類別"), ("ApprovedIndication", "核准適應症"), ("Category", "分類")):
            self.assertEqual(self.catalog["node_types"][kind]["frontend_label"], label)
            self.assertEqual(self.catalog["node_types"][kind]["frontend_label_fallback"]["center"], "搜尋主題")
        self.assertEqual(self.catalog["frontend_label_rules"]["unknown_node_type"], {"center": "搜尋主題", "outer": "關聯節點"})
        self.assertEqual(self.catalog["node_types"]["Trigger"]["frontend_colors"]["legend_color"], "#d9cce8")

    def test_every_observed_v1_field_and_nested_property_is_documented(self):
        snapshot = json.loads((BUILD.ROOT / "data/knowledge_graph/v1/knowledge_map.json").read_text())
        for plural, singular in (("nodes", "node"), ("edges", "edge")):
            observed = {key for row in snapshot[plural] for key in row}
            self.assertEqual(observed, set(self.schema["x-observed-v1-fields"][plural]))
            represented = set(self.schema["$defs"][singular]["properties"]) | set(self.schema["$defs"][singular + "Attributes"]["properties"])
            self.assertLessEqual(observed, represented)
            self.assertTrue(self.schema["$defs"][singular + "Attributes"]["additionalProperties"])
        nested = self.schema["x-observed-v1-fields"]["edges"]["properties"]["properties"]
        self.assertIn("kg_edge_id", nested)
        self.assertIn("evidence_urls", nested)

    def test_required_canonical_contract_and_source_union_types(self):
        self.assertEqual(self.schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(self.schema["required"], ["metadata", "nodes", "edges", "sources"])
        self.assertEqual(self.schema["$defs"]["node"]["required"], ["id", "type", "name", "aliases", "source_ids", "attributes"])
        self.assertEqual(self.schema["$defs"]["edge"]["required"], ["id", "source", "target", "relation", "source_ids", "attributes"])
        self.assertEqual(self.schema["$defs"]["source"]["properties"]["resolution_status"]["enum"], ["linked", "unresolved"])
        self.assertEqual({item["type"] for item in self.schema["$defs"]["sourceReference"]["properties"]["observed_in"]["oneOf"]}, {"string", "array"})

    def test_promoted_attribute_fields_have_explicit_types_without_changing_v1_inventory(self):
        expected = {"ambiguity_required": "boolean", "display_group": "string", "display_priority": "integer",
                    "inverse_label_zh_tw": "string", "label_zh_tw": "string", "user_visible": "boolean"}
        attributes = self.schema["$defs"]["edgeAttributes"]["properties"]
        for field, kind in expected.items():
            self.assertEqual(attributes[field]["type"], kind)
            self.assertEqual(attributes[field]["x-display-name"], BUILD.PROMOTED_DISPLAY[field])
            self.assertNotIn(field, self.schema["x-observed-v1-fields"]["edges"])
        snapshot = json.loads((BUILD.ROOT / "data/knowledge_graph/v1/knowledge_map.json").read_text())
        self.assertEqual(self.schema["x-observed-v1-fields"], {kind: BUILD.field_inventory(snapshot[kind]) for kind in ("nodes", "edges")})

    def test_metadata_dates_unique_ids_and_source_resolution_contract(self):
        metadata = self.schema["properties"]["metadata"]
        self.assertEqual(metadata["required"], ["schema_version"])
        self.assertTrue(metadata["additionalProperties"])
        fields = metadata["properties"]
        self.assertEqual(fields["schema_version"]["const"], "2.0")
        self.assertEqual(fields["source_sha256"]["pattern"], "^[0-9a-fA-F]{64}$")
        for field in ("node_count", "edge_count", "source_count"):
            self.assertEqual(fields[field]["type"], "integer")
            self.assertEqual(fields[field]["minimum"], 0)
        for field in ("source_path", "normalization_scope", "origin_metadata", "source_reported_counts"):
            self.assertIn("x-display-name", fields[field])
        for kind in ("node", "edge"):
            props = self.schema["$defs"][kind]["properties"]
            self.assertEqual(props["reviewed_at"]["format"], "date")
            self.assertTrue(props["source_ids"]["uniqueItems"])
        self.assertTrue(self.schema["$defs"]["node"]["properties"]["aliases"]["uniqueItems"])
        url = self.schema["$defs"]["sourceReference"]["properties"]["url"]
        self.assertEqual(url["format"], "uri")
        self.assertTrue(url["pattern"].startswith("^https://"))
        rules = self.schema["$defs"]["source"]["allOf"]
        self.assertEqual(rules[0]["if"]["properties"]["resolution_status"]["const"], "linked")
        self.assertEqual(rules[0]["then"]["properties"]["references"]["minItems"], 1)
        self.assertEqual(rules[1]["if"]["properties"]["resolution_status"]["const"], "unresolved")
        self.assertEqual(rules[1]["then"]["properties"]["references"]["maxItems"], 0)

    def test_json_schema_if_validator_already_available(self):
        try:
            import jsonschema
        except ImportError:
            self.skipTest("jsonschema not installed; no installation requested")
        jsonschema.Draft202012Validator.check_schema(self.schema)
        document = {"metadata": {"schema_version": "2.0"}, "nodes": [{"id": "n1", "type": "SkinConcern", "name": "Synthetic",
            "aliases": [], "source_ids": ["s1"], "attributes": {"unknown_original_field": {"preserved": True}}}],
            "edges": [], "sources": [{"id": "s1", "references": [], "resolution_status": "unresolved"}]}
        jsonschema.Draft202012Validator(self.schema).validate(document)
        del document["nodes"][0]["attributes"]
        with self.assertRaises(jsonschema.ValidationError):
            jsonschema.Draft202012Validator(self.schema).validate(document)


if __name__ == "__main__":
    unittest.main()
