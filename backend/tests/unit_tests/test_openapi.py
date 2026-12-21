import json
from pathlib import Path

from pakka.api.openapi import write_openapi


def test_writes_healthz_and_contract(tmp_path: Path) -> None:
    out = tmp_path / "nested" / "openapi.json"
    write_openapi(out)
    spec = json.loads(out.read_text())
    assert "/healthz" in spec["paths"]
    assert "Health" in spec["components"]["schemas"]
    assert b"\r\n" not in out.read_bytes()
