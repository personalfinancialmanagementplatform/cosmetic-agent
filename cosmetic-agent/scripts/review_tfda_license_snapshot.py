#!/usr/bin/env python3
"""Review four pinned drug identities from a local TFDA ZIP, never a live license check.

No network, model, service, or database access. Public fields are allowlisted;
addresses and administration instructions never enter the resulting report.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import csv
from datetime import date
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import signal
import stat
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "data/knowledge_graph/v1/knowledge_map.json"
HANDOFF = ROOT / "data/knowledge_audits/topic_a_drug_handoff_2026-12-01.json"
OUTPUT = ROOT / "data/knowledge_audits/topic_a_license_records_2026-12-01.json"
SOURCE_URL = "https://data.fda.gov.tw/data/opendata/export/36/csv"
MAX_ARCHIVE_BYTES = 16 * 1024 * 1024
MAX_CSV_BYTES = 64 * 1024 * 1024
MAX_ROWS = 100_000
MAX_FIELD_BYTES = 512 * 1024
MAX_SECONDS = 15

FIELDS = {
    "許可證字號": "license_number",
    "中文品名": "name",
    "英文品名": "name_en",
    "註銷狀態": "cancellation_status",
    "註銷日期": "cancellation_date",
    "註銷理由": "cancellation_reason",
    "有效日期": "expiry_date",
    "發證日期": "issue_date",
    "異動日期": "record_updated_at",
    "主成分略述": "active_ingredient_text",
    "劑型": "dosage_form",
    "藥品類別": "drug_category",
    "申請商名稱": "license_holder",
    "製造商名稱": "manufacturer",
    "製造廠國別": "manufacturer_country",
    "適應症": "approved_indication_text",
}
DATE_FIELDS = ("cancellation_date", "expiry_date", "issue_date", "record_updated_at")


def parse_date(value: str, *, checked_at: bool = False):
    """Keep raw fields in output; normalize only explicit Gregorian date syntax."""
    if not value and not checked_at:
        return None
    pattern = r"\d{4}-\d{2}-\d{2}" if checked_at else r"\d{4}([/-])\d{2}\1\d{2}"
    if not isinstance(value, str) or re.fullmatch(pattern, value) is None:
        raise ValueError("invalid date format")
    try:
        return date.fromisoformat(value.replace("/", "-"))
    except ValueError:
        raise ValueError("invalid calendar date") from None


@contextmanager
def time_budget():
    """Hard CLI limit on supported Unix platforms; never replace an active timer."""
    previous_handler = signal.getsignal(signal.SIGALRM)
    if signal.getitimer(signal.ITIMER_REAL) != (0.0, 0.0):
        raise ValueError("an existing alarm is active")

    def expired(_signum, _frame):
        raise TimeoutError("TFDA snapshot review exceeded 15 seconds")

    signal.signal(signal.SIGALRM, expired)
    signal.setitimer(signal.ITIMER_REAL, MAX_SECONDS)
    try:
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, previous_handler)


def check_deadline(deadline):
    if time.monotonic() >= deadline:
        raise TimeoutError("TFDA snapshot review exceeded 15 seconds")


class LimitedReader(io.RawIOBase):
    """Count actual decompressed bytes instead of trusting ZIP metadata alone."""

    def __init__(self, stream, deadline):
        self.stream = stream
        self.deadline = deadline
        self.count = 0

    def readable(self):
        return True

    def readinto(self, buffer):
        check_deadline(self.deadline)
        data = self.stream.read(min(len(buffer), 64 * 1024))
        self.count += len(data)
        if self.count > MAX_CSV_BYTES:
            raise ValueError("CSV exceeds uncompressed byte limit")
        buffer[:len(data)] = data
        return len(data)


def selected_targets(baseline, baseline_hash, handoff):
    if handoff.get("baseline", {}).get("sha256") != baseline_hash:
        raise ValueError("baseline hash differs from handoff")
    nodes = {node["id"]: node for node in baseline["nodes"]}
    if len(nodes) != len(baseline["nodes"]):
        raise ValueError("duplicate baseline node IDs")
    products = handoff.get("products", [])
    if len(products) != 4 or len({p["node_id"] for p in products}) != 4:
        raise ValueError("handoff must select four distinct identities")
    targets = {}
    for product in products:
        node = nodes.get(product["node_id"])
        if node is None or node.get("type") != "DrugProduct":
            raise ValueError("handoff product absent from baseline")
        license_number = product["dataset_locator"]["record_key_value"]
        if not license_number or node.get("license_number") != license_number:
            raise ValueError("handoff license differs from baseline")
        if license_number in targets:
            raise ValueError("handoff licenses are not distinct")
        targets[license_number] = node
    return targets


def read_selected(archive_path, targets, deadline):
    """Scan the entire CSV, including after the fourth match, to reject duplicates."""
    previous_field_limit = csv.field_size_limit(MAX_FIELD_BYTES)
    matches = {}
    try:
        with Path(archive_path).open("rb") as archive:
            archive.seek(0, io.SEEK_END)
            archive_bytes = archive.tell()
            if archive_bytes > MAX_ARCHIVE_BYTES:
                raise ValueError("archive exceeds compressed byte limit")
            archive.seek(0)
            digest = hashlib.sha256()
            for chunk in iter(lambda: archive.read(64 * 1024), b""):
                check_deadline(deadline)
                digest.update(chunk)
            archive.seek(0)
            with zipfile.ZipFile(archive) as package:
                members = package.infolist()
                if len(members) != 1:
                    raise ValueError("archive must contain exactly one CSV member")
                member = members[0]
                path = PurePosixPath(member.filename)
                if (path.is_absolute() or ".." in path.parts or "\\" in member.filename
                        or ":" in member.filename or member.is_dir()
                        or path.suffix.lower() != ".csv"
                        or stat.S_ISLNK(member.external_attr >> 16)):
                    raise ValueError("unsafe CSV member path or type")
                if member.flag_bits & 1:
                    raise ValueError("encrypted archives are not supported")
                if member.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
                    raise ValueError("unsupported ZIP compression")
                if member.file_size > MAX_CSV_BYTES:
                    raise ValueError("CSV exceeds uncompressed byte limit")
                with package.open(member) as raw:
                    limited = LimitedReader(raw, deadline)
                    with io.TextIOWrapper(io.BufferedReader(limited), encoding="utf-8-sig", newline="") as text:
                        reader = csv.reader(text, strict=True)
                        headers = next(reader, None)
                        if (not headers or len(headers) != len(set(headers))
                                or not set(FIELDS).issubset(headers)):
                            raise ValueError("missing or duplicate CSV columns")
                        positions = {name: headers.index(name) for name in FIELDS}
                        row_count = 0
                        for row_count, row in enumerate(reader, start=1):
                            check_deadline(deadline)
                            if row_count > MAX_ROWS:
                                raise ValueError("CSV exceeds row limit")
                            if len(row) != len(headers):
                                raise ValueError("CSV row has invalid columns")
                            if any(len(value.encode("utf-8")) > MAX_FIELD_BYTES for value in row):
                                raise ValueError("CSV field exceeds byte limit")
                            license_number = row[positions["許可證字號"]]
                            if license_number not in targets:
                                continue
                            if license_number in matches:
                                raise ValueError("duplicate selected license in CSV")
                            values = {field: row[positions[column]] for column, field in FIELDS.items()}
                            if not values["name"]:
                                raise ValueError("selected license has no Chinese name")
                            for field in DATE_FIELDS:
                                parse_date(values[field])
                            matches[license_number] = {"csv_row": row_count + 1, "fields": values}
                    if limited.count != member.file_size:
                        raise ValueError("CSV byte count differs from ZIP metadata")
                if set(matches) != set(targets):
                    raise ValueError("missing selected license in CSV")
        return matches, {
            "sha256": digest.hexdigest(), "bytes": archive_bytes,
            "csv_member": member.filename, "csv_bytes": limited.count,
            "csv_data_rows": row_count, "complete_csv_scanned": True,
        }
    finally:
        csv.field_size_limit(previous_field_limit)


def review_archive(archive_path, checked_at, baseline, baseline_hash, handoff):
    checked_date = parse_date(checked_at, checked_at=True)
    deadline = time.monotonic() + MAX_SECONDS
    targets = selected_targets(baseline, baseline_hash, handoff)
    matches, archive = read_selected(archive_path, targets, deadline)
    records, updates = [], []
    for license_number, old in sorted(targets.items()):
        check_deadline(deadline)
        matched = matches[license_number]
        fields = matched["fields"]
        comparisons = []
        for field, observed in fields.items():
            if field == "name_en":
                expected = old.get("aliases", [])
                comparison = "exact_membership_in_baseline_aliases"
                equal = bool(observed) and observed in expected
            else:
                expected = old.get(field)
                comparison = "exact_raw_value"
                equal = field in old and observed == expected
            comparisons.append({"field": field, "comparison": comparison,
                                "expected_old": expected, "source_checked_value": observed,
                                "matches_baseline": equal})
        expiry = parse_date(fields["expiry_date"])
        expiry_comparison = ("unknown_no_expiry_in_snapshot" if expiry is None else
                             "expired" if expiry < checked_date else
                             "not_expired_relative_to_checked_date")
        differences = [item for item in comparisons if not item["matches_baseline"]]
        parsed_dates = {field: parse_date(fields[field]) for field in DATE_FIELDS}
        records.append({
            "node_id": old["id"], "csv_row": matched["csv_row"], "fields": fields,
            "date_values_iso": {field: parsed.isoformat() if parsed else None
                                for field, parsed in parsed_dates.items()},
            "identity_match": "exact_full_license_number_unique_in_complete_snapshot",
            "comparisons": comparisons, "differences": differences,
            "review_status": "needs-review", "clinical_approval": False,
            "current_license_status": "unknown_not_live_verified",
            "expiry_date_comparison": expiry_comparison,
            "expiry_date_comparison_is_live_status": False,
            "blank_cancellation_means_current_valid": False,
            "baseline_review_status": old.get("review_status"),
        })
        updates.append({
            "node_id": old["id"], "expected_baseline_sha256": baseline_hash,
            "expected_old": {field: old.get(field) for field in fields if field != "name_en"},
            "expected_old_aliases": old.get("aliases", []),
            "expected_old_review_status": old.get("review_status"),
            "source_checked_values": fields, "changed_fields": [d["field"] for d in differences],
            "review_status": "needs-review", "clinical_approval": False,
            "application_allowed": False,
        })
    return {
        "schema_version": 1, "report_id": "topic-a-license-records-2026-12-01",
        "source_id": "tfda-drug-licenses-36-snapshot-20261201",
        "source_url": SOURCE_URL, "retrieved_at": checked_at, "checked_at": checked_at,
        "retrieved_at_basis": "caller-declared retrieval date; offline tool performs no download",
        "archive": archive, "baseline_sha256": baseline_hash,
        "review_status": "needs-review", "clinical_approval": False,
        "scope": "four exact-license public records in a local official-export snapshot; not live verification",
        "records": records, "candidate_node_updates": updates,
        "limits": {"maximum_archive_bytes": MAX_ARCHIVE_BYTES, "maximum_csv_bytes": MAX_CSV_BYTES,
                   "maximum_rows": MAX_ROWS, "maximum_field_bytes": MAX_FIELD_BYTES,
                   "maximum_seconds": MAX_SECONDS, "network_requests": 0, "model_requests": 0,
                   "database_writes": 0, "baseline_or_handoff_changes": 0,
                   "status_promotion_allowed": False, "original_historical_source_restored": False,
                   "same_ingredient_or_similar_name_means_same_product": False},
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--checked-at", required=True, help="Retrieval/check date, YYYY-MM-DD")
    args = parser.parse_args()
    with time_budget():
        baseline_bytes = BASELINE.read_bytes()
        report = review_archive(args.archive, args.checked_at, json.loads(baseline_bytes),
                                hashlib.sha256(baseline_bytes).hexdigest(), json.loads(HANDOFF.read_text()))
        encoded = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=OUTPUT.parent,
                                             prefix=".tfda-review-", suffix=".tmp", delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(encoded)
            os.replace(temporary, OUTPUT)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    print(json.dumps({"output": str(OUTPUT.relative_to(ROOT)), "records": len(report["records"]),
                      "csv_data_rows": report["archive"]["csv_data_rows"],
                      "review_status": report["review_status"]}))


if __name__ == "__main__":
    main()
