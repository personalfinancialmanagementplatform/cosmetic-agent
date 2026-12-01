"""Frontend record validation and error sanitization with an in-memory store."""
from __future__ import annotations

import socket
import unittest
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.routes.skin_records import create_skin_record_router
from app.services.skin_record_service import SkinRecordService
from schemas.tracking_schema import RecordDraft


def client_for(service):
    app = FastAPI()
    app.include_router(create_skin_record_router(owner_resolver=lambda _request, _proposed: "owner", service=service))
    return TestClient(app, raise_server_exceptions=False)


class SkinRecordInputTests(unittest.TestCase):
    def setUp(self):
        network = patch.object(socket, "create_connection", side_effect=AssertionError("Network forbidden"))
        network.start()
        self.addCleanup(network.stop)
        self.saved = []

        def save(_store, user_id, draft):
            RecordDraft(**{key: value for key, value in draft.items() if key != "record_date"})
            self.saved.append((user_id, draft))
            return {"record_id": "fake-record"}

        self.service = SkinRecordService(store_provider=lambda: object(), save_record=save,
                                         build_report=lambda **_kwargs: None,
                                         render_report_text=lambda _report: "")
        self.payload = {"recordDate": "2026-12-01", "region": "左臉頰",
                        "conditions": ["乾燥"], "severity": 2, "notes": "測試資料", "user_id": "someone-else"}

    def test_valid_payload_preserves_date_and_uses_authenticated_owner(self):
        with client_for(self.service) as client:
            response = client.post("/api/skin-records/frontend", json=self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.saved[0][0], "owner")
        self.assertEqual(self.saved[0][1]["record_date"], "2026-12-01")
        self.assertEqual(self.saved[0][1]["issue"], "dryness")
        self.assertEqual(self.saved[0][1]["zone"], "left_cheek")

    def test_bad_dates_and_fields_return_422_without_saving(self):
        changes = [{"recordDate": "yesterday"}, {"recordDate": "2026-02-30"},
                   {"recordDate": "20261201"}, {"severity": 0}, {"severity": 6},
                   {"conditions": []}, {"conditions": [" "]}, {"region": " "},
                   {"conditions": ["invented-condition"]}, {"region": "invented-region"}]
        with client_for(self.service) as client:
            for change in changes:
                with self.subTest(change=change):
                    response = client.post("/api/skin-records/frontend", json={**self.payload, **change})
                    self.assertEqual(response.status_code, 422)
        self.assertEqual(self.saved, [])

    def test_storage_errors_do_not_leak_internal_exception(self):
        class FailingService:
            def create_from_frontend(self, **_kwargs):
                raise RuntimeError("private-db-password-and-host")

            def eligibility(self, **_kwargs):
                raise RuntimeError("private-db-password-and-host")

        with client_for(FailingService()) as client:
            for method, path in (("POST", "/api/skin-records/frontend"), ("GET", "/api/skin-reports/current")):
                with self.assertLogs("app.api.routes.skin_records", level="ERROR") as logs:
                    response = client.request(method, path, json=self.payload if method == "POST" else None)
                self.assertEqual(response.status_code, 500)
                self.assertNotIn("private-db", response.text)
                self.assertNotIn("private-db", " ".join(logs.output))

    def test_explicit_http_errors_are_not_misreported_as_500(self):
        class ForbiddenService:
            def create_from_frontend(self, **_kwargs):
                raise HTTPException(403, "Forbidden")

        with client_for(ForbiddenService()) as client:
            self.assertEqual(client.post("/api/skin-records/frontend", json=self.payload).status_code, 403)


if __name__ == "__main__":
    unittest.main()
