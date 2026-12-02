"""Both listeners over real sockets: member submission (two envelopes) -> sealed event stream -> Desk."""
from __future__ import annotations

import hashlib
import threading
import time

import pytest

from core.transport import HubClient, HubHTTPError
from encryption.evidence_crypto import read_header
from simulation.member_client import MemberAPIError, MemberClient
from simulation.scenario import prepare_image


def wait_for(events, kind, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        for event in events:
            if event.get("type") == kind:
                return event
        time.sleep(0.1)
    raise AssertionError(f"no {kind} event: {[e.get('type') for e in events]}")


def test_member_to_desk_end_to_end(hub_servers):
    settings, service = hub_servers["settings"], hub_servers["service"]
    member = MemberClient(settings.member_public_url, lang="fr").start()
    events: list[dict] = []
    stop = threading.Event()
    member.listen(events.append, stop)
    time.sleep(0.3)
    image = prepare_image({"media": {"generator": "qr_sticker", "qr": "https://twint-parking-pay.example/z", "seed": 2}})
    report_id = member.submit(text="Autocollant sur l'horodateur", channel="qr", image=image.meta, image_bytes=image.data, consent=True)
    assessment = wait_for(events, "assessment")["report"]
    assert assessment["report_id"] == report_id and assessment["qr"][0]["payload"].startswith("https://twint-parking-pay")
    assert assessment["privacy"]["image_stored"] is True

    stored = service.store.evidence(report_id)
    blob = open(stored["path"], "rb").read()
    header, _, _ = read_header(blob)
    assert [r["cn"] for r in header["recipients"]] == ["tcs-desk"]          # the hub cannot open it

    desk = HubClient.for_identity("tcs-desk", settings)
    detail = desk.get_json(f"/api/v1/desk/reports/{report_id}")
    assert detail["evidence"]["available"] and detail["image"]["mode"] == "lossless"
    cipher = desk.get_bytes(f"/api/v1/desk/reports/{report_id}/evidence")
    assert hashlib.sha256(cipher).hexdigest() == stored["sha256"]

    desk.post_json(f"/api/v1/desk/reports/{report_id}/review", {"verdict": "scam", "risk_percent": 95, "reply": "C'est une arnaque."})
    update = wait_for(events, "assessment_update")
    assert update["assessment"]["risk_percent"] == 95 and update["assessment"]["source"] == "expert"
    stop.set()


def test_member_api_refuses_replay_and_foreign_reports(hub_servers):
    settings = hub_servers["settings"]
    alice = MemberClient(settings.member_public_url).start()
    mallory = MemberClient(settings.member_public_url).start()
    body = alice.build_submission(text="pay CHF 2 at https://x-post.example", channel="sms")
    report_id = alice.post_raw("/api/member/reports", body)["report_id"]
    with pytest.raises(MemberAPIError) as replay:
        alice.post_raw("/api/member/reports", body)
    assert replay.value.status == 422
    with pytest.raises(MemberAPIError) as foreign:
        mallory.feedback(report_id, "wrong_assessment")
    assert foreign.value.status == 403


def test_desk_requires_signed_tcs_desk_identity(hub_servers):
    settings = hub_servers["settings"]
    assert HubClient.for_identity("tcs-desk", settings).get_json("/api/v1/desk/snapshot")["queue_counts"] is not None
    with pytest.raises(HubHTTPError) as wrong:
        HubClient.for_identity("test-client", settings).get_json("/api/v1/desk/snapshot")
    assert wrong.value.status == 403
