from types import SimpleNamespace

from app.services.skin_record_service import SkinRecordService


class FakeStore:
    def __init__(self):
        self.saved = []
        self.updated = None
        self.deleted = None

    def query(self, user_id, **kwargs):
        return [{"user_id": user_id, **kwargs}]

    def update(self, user_id, record_id, fields):
        self.updated = (user_id, record_id, fields)
        return True

    def delete(self, user_id, record_id):
        self.deleted = (user_id, record_id)
        return True

    def check_eligibility(self, user_id, min_days):
        return {"eligible": True, "user_id": user_id, "min_days": min_days}


def build_service():
    store = FakeStore()
    def save_record(active_store, user_id, draft):
        active_store.saved.append((user_id, draft))
        return {"record_id": "r1"}
    service = SkinRecordService(
        store_provider=lambda: store,
        save_record=save_record,
        build_report=lambda active_store, user_id: SimpleNamespace(model_dump=lambda: {"user_id": user_id}),
        render_report_text=lambda report: "report-text",
    )
    return service, store


def test_skin_record_service_crud_and_report():
    service, store = build_service()
    result = service.create(
        user_id="u1", issue="dryness", zone="chin", severity=3,
        note="note", products=["p1"], duration_days=2,
    )
    assert result == {"record_id": "r1"}
    assert service.list(user_id="u1", date_from=None, date_to=None)[0]["user_id"] == "u1"
    assert service.patch(user_id="u1", record_id="r1", fields={"severity": 2}) is True
    assert service.delete(user_id="u1", record_id="r1") is True
    assert service.eligibility(user_id="u1")["eligible"] is True
    text, report = service.build_current_report(user_id="u1")
    assert text == "report-text"
    assert report.model_dump() == {"user_id": "u1"}
    assert store.updated == ("u1", "r1", {"severity": 2})
    assert store.deleted == ("u1", "r1")


def test_skin_record_service_maps_frontend_payload():
    service, store = build_service()
    service.create_from_frontend(
        user_id="u1",
        region="left_cheek",
        conditions=["tightness", "roughness"],
        severity=4,
        notes="乾",
    )
    user_id, draft = store.saved[-1]
    assert user_id == "u1"
    assert draft == {
        "intent": "create",
        "issue": "dryness",
        "zone": "left_cheek",
        "severity": 4,
        "note": "乾（另有：roughness）",
        "products": [],
    }
