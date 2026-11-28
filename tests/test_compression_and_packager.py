import gzip
import json
from pathlib import Path

from client.packager import package_evidence
from core.compression import compress_text, sha256_file
from core.schema import SecurityEvent


def test_gzip_is_lossless(tmp_path):
    source = tmp_path / "sample.log"
    destination = tmp_path / "sample.log.gz"
    source.write_text("one log line\nsecond log line\n" * 20, encoding="utf-8")
    compress_text(source, destination, "gzip")
    with gzip.open(destination, "rt", encoding="utf-8") as handle:
        assert handle.read() == source.read_text(encoding="utf-8")


def test_packager_keeps_metadata_lossless_and_logs_compressed(tmp_path, make_event):
    event = make_event("evt-pack-0001", "org-one")
    log = tmp_path / "incident.log"
    log.write_text(("event text " * 100) + "\ncontact analyst@example.org token=private-token\n", encoding="utf-8")
    output = tmp_path / "package"
    result = package_evidence(event, output, logs=[log], text_codec="gzip")
    manifest = json.loads((output / "manifest.json").read_text())
    packaged_event = json.loads((output / "event.json").read_text())
    assert manifest["metadata_encoding"].startswith("UTF-8 JSON")
    assert manifest["attachments"][0]["codec"] == "gzip"
    assert packaged_event["attachments"][0]["original_sha256"] == sha256_file(log)
    with gzip.open(output / "attachments" / "incident.log.gz", "rt", encoding="utf-8") as handle:
        sanitised_text = handle.read()
    assert "analyst@example.org" not in sanitised_text
    assert "private-token" not in sanitised_text
    assert "[REDACTED_EMAIL]" in sanitised_text
    assert Path(result["archive"]).is_file()
