import hashlib

from fastapi.testclient import TestClient

from hub import evidence_api


def test_evidence_upload_and_hash_verification(tmp_path, monkeypatch):
    monkeypatch.setattr(evidence_api, "EVIDENCE_ROOT", tmp_path)
    client = TestClient(evidence_api.app)
    body = b"synthetic compressed evidence bytes"
    response = client.post(
        "/api/v1/evidence",
        data={"organisation_id": "org-one", "event_id": "evt-evidence-0001", "attachment_id": "att-123456"},
        files={"file": ("evidence.gz", body, "application/octet-stream")},
    )
    assert response.status_code == 200
    assert response.json()["sha256"] == hashlib.sha256(body).hexdigest()
    stored = tmp_path / "org-one" / "evt-evidence-0001" / "att-123456"
    assert stored.read_bytes() == body
    assert client.get("/api/v1/status").status_code == 200
    assert client.get("/api/v1/events").status_code == 200
