"""Offline contract checks for public ingredient disclosure extraction."""

import importlib.util
import copy
import json
from pathlib import Path
import sys
import unittest

PATH = (
    Path(__file__).resolve().parents[2]
    / "scripts/ingredients/collect_product_sources.py"
)
spec = importlib.util.spec_from_file_location("product_sources", PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
sys.path.insert(0, str(PATH.parent))
import apply_product_source_patch as writer
from parse_product_disclosures import parse, single


class Sources(unittest.TestCase):
    def test_identity_requires_same_sku_and_public_retailer(self):
        self.assertEqual(
            module.identity(
                {
                    "sku": "OLIVEYOUNG-GA123",
                    "source_url": "https://global.oliveyoung.com/product/detail?prdtNo=GA123",
                }
            ),
            "GA123",
        )
        for url in [
            "http://localhost/",
            "https://global.oliveyoung.com/product/detail?prdtNo=GA456",
            "https://evil.example/product/detail?prdtNo=GA123",
        ]:
            self.assertIsNone(
                module.identity({"sku": "OLIVEYOUNG-GA123", "source_url": url})
            )

    def test_menu_and_featured_ingredients_are_not_full_disclosure(self):
        self.assertEqual(
            module.disclosure({"featuredIngredients": ["Glycerin"]}, "GA123")["status"],
            "missing_disclosure",
        )
        self.assertEqual(
            module.disclosure(
                {
                    "description": [
                        {
                            "prdtNo": "GA456",
                            "prdtNotcItemCode": "045",
                            "codeDtlName": "Ingredients",
                            "itemCont": "Water, Glycerin, Ceramide NP",
                        }
                    ]
                },
                "GA123",
            )["status"],
            "missing_or_ambiguous_ingredients",
        )

    def test_only_exact_labeled_disclosure_is_accepted(self):
        row = {
            "prdtNo": "GA123",
            "prdtNotcItemCode": "045",
            "codeDtlName": "Ingredients",
            "itemCont": "Water, Glycerin, Ceramide NP",
        }
        result = module.disclosure({"description": [row]}, "GA123")
        self.assertEqual(result["ingredient_text"], row["itemCont"])
        self.assertEqual(len(result["source_sha256"]), 64)
        self.assertEqual(
            module.disclosure({"description": [row, row]}, "GA123")["status"],
            "missing_or_ambiguous_ingredients",
        )

    def test_numeric_locants_and_botanical_parentheses_are_preserved(self):
        self.assertEqual(
            module.parse_single_formula(
                "Water, 1,2-Hexanediol, Butyrospermum Parkii (Shea) Butter, Glycerin"
            ),
            [
                "Water",
                "1,2-Hexanediol",
                "Butyrospermum Parkii (Shea) Butter",
                "Glycerin",
            ],
        )

    def test_options_mixed_formulas_and_missing_disclosures_need_review(self):
        for raw in [
            "[Cream] Water, Glycerin, Ceramide NP",
            "Toner:\nWater, Glycerin, Ceramide NP",
            "Water, Glycerin, Cream 30ml, Water, Ceramide NP",
            "Refer to package",
            "Water, Glycerin, 水",
            "1) Cream\nWater, Glycerin, Sodium Hyaluronate",
            "Water, Glycerin, Water",
        ]:
            self.assertIsNone(module.parse_single_formula(raw), raw)

    def test_derivatives_are_not_renamed(self):
        self.assertEqual(
            module.parse_single_formula(
                "Water, Sodium Hyaluronate, Ceramide NP, Ethylhexylglycerin"
            ),
            ["Water", "Sodium Hyaluronate", "Ceramide NP", "Ethylhexylglycerin"],
        )

    def test_unresolved_footnotes_remain_review_only(self):
        self.assertIsNone(module.parse_single_formula("Water*, Glycerin*, Ceramide NP"))

    def test_set_sku_requires_exact_matching_source(self):
        self.assertEqual(
            module.identity(
                {
                    "sku": "OLIVEYOUNG-GS123",
                    "source_url": "https://global.oliveyoung.com/product/detail?prdtNo=GS123",
                }
            ),
            "GS123",
        )
        self.assertIsNone(
            module.identity(
                {
                    "sku": "OLIVEYOUNG-GS123",
                    "source_url": "https://global.oliveyoung.com/product/detail?prdtNo=GA123",
                }
            )
        )

    def test_formatting_does_not_invent_ingredient_boundaries(self):
        self.assertEqual(
            single("Water,\r\n\r\n Glycerin, Ceramide NP,\r\n"),
            ["Water", "Glycerin", "Ceramide NP"],
        )
        self.assertIsNone(single("Water, Glycerin\nCeramide NP, Sodium Hyaluronate"))

    def test_variant_panels_remain_separate(self):
        t, v, r = parse(
            "[Toner] Water, Glycerin, Sodium Hyaluronate\n[Cream] Water, Ceramide NP, Squalane"
        )
        self.assertIsNone(t)
        self.assertEqual([x["label"] for x in v], ["Toner", "Cream"])
        self.assertNotIn("Ceramide NP", v[0]["ingredients_inci"])
        self.assertNotIn("Glycerin", v[1]["ingredients_inci"])

    def test_unassigned_or_incomplete_panels_reject_entire_variant_parse(self):
        for s in [
            "Unknown cream\n[Toner] Water, Glycerin, Sodium Hyaluronate",
            "[Toner] Water, Glycerin, Sodium Hyaluronate\n[Cream] See package",
            "[Toner] Water, Glycerin, Sodium Hyaluronate\n[Toner] Water, Ceramide NP, Squalane",
        ]:
            t, v, r = parse(s)
            self.assertIsNone(t)
            self.assertEqual(v, [])
            self.assertTrue(r)

    def test_single_labeled_component_is_not_whole_set_formula(self):
        t, v, r = parse(
            "1. Toner 500ml (Main Item)\nWater, Glycerin, Sodium Hyaluronate"
        )
        self.assertIsNone(t)
        self.assertEqual(len(v), 1)
        self.assertEqual(v[0]["label"], "1. Toner 500ml (Main Item)")

    def test_encoded_angle_headers_are_preserved(self):
        t, v, r = parse(
            "&lt;Toner&gt;\nWater, Glycerin, Sodium Hyaluronate\n&lt;Cream&gt;\nWater, Ceramide NP, Squalane"
        )
        self.assertIsNone(t)
        self.assertEqual([x["label"] for x in v], ["Toner", "Cream"])

    def test_long_unique_disclosure_preserves_order_and_has_bound(self):
        tokens = ["Ingredient " + str(i) for i in range(230)]
        self.assertEqual(single(", ".join(tokens)), tokens)
        self.assertIsNone(single(", ".join("Ingredient " + str(i) for i in range(513))))

    def test_explicit_alternate_separator_and_bullet(self):
        self.assertEqual(
            single("Water@Glycerin@1,2-Hexanediol"),
            ["Water", "Glycerin", "1,2-Hexanediol"],
        )
        self.assertEqual(
            single("■ Water, Glycerin, Ceramide NP"),
            ["Water", "Glycerin", "Ceramide NP"],
        )

    def test_url_repair_requires_source_identity_and_same_name(self):
        path = (
            PATH.parents[2]
            / "data/product_review/ingredient-sources-20261203/patch.json"
        )
        plan = json.loads(path.read_text())
        plan["changes"] = plan["changes"][:1]
        row = plan["changes"][0]
        url = row["expected_source_url"]
        row["expected_source_url"] = ""
        row["patch"]["source_url"] = url
        row["source_identity"] = {
            "status": "exact_sku_identity",
            "sku": row["sku"],
            "source_url": url,
            "checked_at": "2026-12-03",
            "source_name": row["name"],
        }
        writer.validate(plan)
        row["source_identity"]["source_name"] = "Different formula product"
        with self.assertRaises(AssertionError):
            writer.validate(plan)

    def test_variant_payload_cannot_inject_ingredients(self):
        path = (
            PATH.parents[2]
            / "data/product_review/ingredient-sources-20261203/patch.json"
        )
        plan = json.loads(path.read_text())
        plan["changes"] = plan["changes"][:1]
        plan["parser_version"] = 2
        patch = plan["changes"][0]["patch"]
        t, v, r = parse(patch["ingredients_disclosure_text"])
        patch["ingredients_disclosure_variants_json"] = json.dumps(v)
        patch["ingredients_disclosure_review_reason"] = r or ""
        writer.validate(plan)
        patch["ingredients_disclosure_variants_json"] = json.dumps(
            [{"label": "Invented", "ingredients_inci": ["Glycerin"]}]
        )
        with self.assertRaises(AssertionError):
            writer.validate(plan)

    def test_writer_rejects_altered_source_or_ambiguous_formula(self):
        plan_path = (
            PATH.parents[2]
            / "data/product_review/ingredient-sources-20261203/patch.json"
        )
        plan = json.loads(plan_path.read_text())
        self.assertEqual(len(writer.validate(plan)), len(plan["changes"]))
        for mutate in (
            lambda p: p["changes"][0]["patch"].update(
                ingredients_disclosure_text="Water, Glycerin, Wrong"
            ),
            lambda p: p["changes"][0]["patch"].update(unrelated_property="bad"),
            lambda p: p["changes"][0]["patch"].update(
                ingredients_disclosure_source_url="https://example.com"
            ),
        ):
            changed = copy.deepcopy(plan)
            mutate(changed)
            with self.assertRaises(AssertionError):
                writer.validate(changed)
        ambiguous = next(
            r
            for r in plan["changes"]
            if r["patch"]["ingredients_disclosure_parse_status"]
            == "needs_variant_review"
        )
        ambiguous["patch"]["ingredients_inci"] = ["Water", "Glycerin", "Ceramide NP"]
        with self.assertRaises(AssertionError):
            writer.validate(plan)


if __name__ == "__main__":
    unittest.main()
