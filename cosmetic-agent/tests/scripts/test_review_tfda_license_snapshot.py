"""Small offline fixtures for complete-snapshot identity review; never downloads."""
from copy import deepcopy
import csv
import hashlib
import io
import json
from pathlib import Path
import socket
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import review_tfda_license_snapshot as review


class LicenseSnapshotTests(unittest.TestCase):
    def setUp(self):
        self.socket_patch = patch.object(socket, "socket", side_effect=AssertionError("network forbidden"))
        self.socket_patch.start()
        self.addCleanup(self.socket_patch.stop)
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.archive = Path(self.directory.name) / "snapshot.zip"
        self.nodes, self.rows, self.products = [], [], []
        for index in range(4):
            license_number = f"衛署藥製字第{index + 1:06d}號"
            values = {field: "" for field in review.FIELDS.values()}
            values.update(license_number=license_number, name=f"藥品 {index}", name_en=f"PRODUCT {index}",
                          expiry_date="2027/01/01", issue_date="2000/01/01", record_updated_at="2026/11/30",
                          active_ingredient_text=f"INGREDIENT {index}", dosage_form=f"劑型 {index}",
                          manufacturer=f"製造商 {index}", manufacturer_country="TW",
                          license_holder=f"申請商 {index}", drug_category="須由醫師處方使用",
                          approved_indication_text=f"適應症 {index}")
            node = {field: value for field, value in values.items()
                    if field not in (*review.DATE_FIELDS, "cancellation_reason", "name_en")}
            node.update(id=f"drug_{index}", type="DrugProduct", aliases=[values["name_en"]],
                        review_status="needs-review", snapshot_status="historical_only")
            self.nodes.append(node)
            self.rows.append({column: values[field] for column, field in review.FIELDS.items()})
            self.products.append({"node_id": node["id"], "dataset_locator": {"record_key_value": license_number}})
        self.baseline = {"nodes": self.nodes}
        self.baseline_hash = hashlib.sha256(json.dumps(self.baseline).encode()).hexdigest()
        self.handoff = {"baseline": {"sha256": self.baseline_hash}, "products": self.products}

    def archive_rows(self, rows=None, headers=None, member="licenses.csv", extra=None):
        headers = list(review.FIELDS) if headers is None else headers
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(headers)
        for row in self.rows if rows is None else rows:
            writer.writerow([row.get(column, "") for column in headers] if isinstance(row, dict) else row)
        with zipfile.ZipFile(self.archive, "w", compression=zipfile.ZIP_DEFLATED) as package:
            package.writestr(member, "\ufeff" + buffer.getvalue())
            if extra:
                package.writestr(extra, "unexpected")

    def run_review(self, checked_at="2026-12-01"):
        return review.review_archive(self.archive, checked_at, self.baseline, self.baseline_hash, self.handoff)

    def test_four_exact_identities_remain_distinct_and_unapproved(self):
        self.rows[0]["有效日期"] = "2026/11/30"
        self.rows[1]["有效日期"] = "2026/12/01"
        self.rows[2]["有效日期"] = ""
        self.rows[3]["註銷狀態"] = "已註銷"
        self.rows[3]["註銷日期"] = "2026/01/01"
        self.rows[3]["中文品名"] = "不同品名"
        for row in self.rows:
            row["申請商地址"] = "address-not-for-output"
            row["用法用量"] = "administration-not-for-output"
        self.archive_rows(headers=[*review.FIELDS, "申請商地址", "用法用量"])
        baseline_before, handoff_before = deepcopy(self.baseline), deepcopy(self.handoff)
        report = self.run_review()
        self.assertEqual(len(report["records"]), 4)
        self.assertEqual(len({r["node_id"] for r in report["records"]}), 4)
        self.assertTrue(report["archive"]["complete_csv_scanned"])
        self.assertEqual(report["archive"]["csv_data_rows"], 4)
        self.assertEqual(report["archive"]["sha256"], hashlib.sha256(self.archive.read_bytes()).hexdigest())
        for record in report["records"]:
            self.assertEqual(set(record["fields"]), set(review.FIELDS.values()))
            self.assertEqual(record["review_status"], "needs-review")
            self.assertFalse(record["clinical_approval"])
            self.assertEqual(record["current_license_status"], "unknown_not_live_verified")
            self.assertFalse(record["blank_cancellation_means_current_valid"])
            self.assertNotIn("name_en", [d["field"] for d in record["differences"]])
        self.assertEqual([r["expiry_date_comparison"] for r in report["records"]][:3],
                         ["expired", "not_expired_relative_to_checked_date", "unknown_no_expiry_in_snapshot"])
        changed = next(r for r in report["records"] if r["node_id"] == "drug_3")
        self.assertIn("name", [d["field"] for d in changed["differences"]])
        self.assertTrue(all(not update["application_allowed"] for update in report["candidate_node_updates"]))
        self.assertNotIn("address-not-for-output", json.dumps(report))
        self.assertNotIn("administration-not-for-output", json.dumps(report))
        self.assertEqual((self.baseline, self.handoff), (baseline_before, handoff_before))

    def test_english_name_uses_exact_alias_match_without_promotion(self):
        self.rows[0]["英文品名"] = "product 0"
        self.archive_rows()
        difference = next(d for d in self.run_review()["records"][0]["differences"] if d["field"] == "name_en")
        self.assertEqual(difference["expected_old"], ["PRODUCT 0"])
        self.assertEqual(difference["comparison"], "exact_membership_in_baseline_aliases")

    def test_duplicate_after_four_matches_rejected(self):
        self.archive_rows(rows=[*self.rows, self.rows[0]])
        with self.assertRaisesRegex(ValueError, "duplicate selected license"):
            self.run_review()

    def test_missing_or_prefix_only_license_rejected(self):
        for rows in (self.rows[:3], [*self.rows[:3], {**self.rows[3], "許可證字號": "000004"}]):
            with self.subTest(rows=len(rows)):
                self.archive_rows(rows=rows)
                with self.assertRaisesRegex(ValueError, "missing selected license"):
                    self.run_review()

    def test_compressed_uncompressed_and_row_budgets(self):
        self.archive_rows()
        for constant, limit, message in (("MAX_ARCHIVE_BYTES", 1, "compressed byte limit"),
                                          ("MAX_CSV_BYTES", 2, "uncompressed byte limit"),
                                          ("MAX_ROWS", 3, "row limit")):
            with self.subTest(budget=constant), patch.object(review, constant, limit):
                with self.assertRaisesRegex(ValueError, message):
                    self.run_review()

    def test_utf8_field_byte_limit(self):
        self.rows[0]["適應症"] = "字" * (review.MAX_FIELD_BYTES // 3 + 1)
        self.archive_rows()
        with self.assertRaisesRegex(ValueError, "field exceeds byte limit"):
            self.run_review()

    def test_path_traversal_absolute_and_symlink_members_rejected(self):
        symlink = zipfile.ZipInfo("link.csv")
        symlink.create_system = 3
        symlink.external_attr = (stat.S_IFLNK | 0o777) << 16
        for member in ("../licenses.csv", "/licenses.csv", "dir\\licenses.csv", "C:/licenses.csv", symlink):
            with self.subTest(member=str(member)):
                self.archive_rows(member=member)
                with self.assertRaisesRegex(ValueError, "unsafe CSV member"):
                    self.run_review()

    def test_multiple_members_rejected(self):
        self.archive_rows(extra="other.csv")
        with self.assertRaisesRegex(ValueError, "exactly one CSV"):
            self.run_review()

    def test_invalid_columns_and_row_width_rejected(self):
        for headers in (list(review.FIELDS)[1:], [*review.FIELDS, "許可證字號"]):
            with self.subTest(headers=headers):
                self.archive_rows(headers=headers)
                with self.assertRaisesRegex(ValueError, "CSV columns"):
                    self.run_review()
        self.archive_rows(rows=[["wrong-width"]])
        with self.assertRaisesRegex(ValueError, "invalid columns"):
            self.run_review()

    def test_invalid_calendar_date_or_checked_at_rejected(self):
        for invalid in ("2026/02/30", "115/12/01", "2026-1-01", "2026/01-01"):
            with self.subTest(date=invalid):
                self.rows[0]["有效日期"] = invalid
                self.archive_rows()
                with self.assertRaisesRegex(ValueError, "date"):
                    self.run_review()
        with self.assertRaisesRegex(ValueError, "date"):
            self.run_review("2026/12/01")

    def test_hash_and_identity_pins_enforced(self):
        self.archive_rows()
        self.handoff["baseline"]["sha256"] = "wrong"
        with self.assertRaisesRegex(ValueError, "baseline hash"):
            self.run_review()
        self.handoff["baseline"]["sha256"] = self.baseline_hash
        self.handoff["products"][0]["dataset_locator"]["record_key_value"] = "wrong"
        with self.assertRaisesRegex(ValueError, "license differs"):
            self.run_review()

    def test_monotonic_time_limit(self):
        self.archive_rows()
        with patch.object(review.time, "monotonic", side_effect=[0, 16]):
            with self.assertRaises(TimeoutError):
                self.run_review()


if __name__ == "__main__":
    unittest.main()
