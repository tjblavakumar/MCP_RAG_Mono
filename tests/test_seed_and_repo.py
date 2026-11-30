import hashlib
import json
import re
import subprocess
from pathlib import Path

from pypdf import PdfReader

from seed import seed_kb
from seed.build_pdfs import build_all

ROOT = Path(__file__).resolve().parents[1]
FFIEC = ROOT / "seed" / "docs" / "ffiec"


def test_manifest_matches_pdf():
    manifest = json.loads((FFIEC / "MANIFEST.json").read_text(encoding="utf-8"))
    for field in ("title", "official_url", "copy_url", "retrieved_on", "retrieved_by", "sha256", "page_count", "license_note"):
        assert manifest.get(field), field
    pdf = FFIEC / manifest["file"]
    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == manifest["sha256"]
    reader = PdfReader(str(pdf))
    assert len(reader.pages) == manifest["page_count"]
    first = re.sub(r"\s+", "", reader.pages[0].extract_text())
    assert "FFIEC" in first and "InformationSecurity" in first


def test_supermart_pdfs_build_with_required_content(tmp_path):
    built = build_all(tmp_path)
    assert set(built) == {"payments_security_standard", "crypto_payments_vendor_guide"}
    std = PdfReader(str(built["payments_security_standard"]))
    assert len(std.pages) == 4
    text = " ".join(p.extract_text() for p in std.pages).lower()
    assert "pinned" in text and "dependency scan" in text and "crypto" in text and "signing" in text
    assert len(PdfReader(str(built["crypto_payments_vendor_guide"])).pages) == 3


def test_seed_is_idempotent_and_reports_failures(monkeypatch, capsys):
    store = []

    class Resp:
        def __init__(self, data):
            self._d = data

        def raise_for_status(self):
            pass

        def json(self):
            return self._d

    def get(url, timeout=0):
        return Resp({"ok": True} if url.endswith("/health") else {"documents": list(store)})

    def post(url, json=None, timeout=0):
        store.append({"name": json["doc_name"], "chunk_count": 7})
        return Resp({"status": "success", "chunk_count": 7})

    monkeypatch.setattr(seed_kb.requests, "get", get)
    monkeypatch.setattr(seed_kb.requests, "post", post)
    assert seed_kb.seed("http://127.0.0.1:8001", wait_s=0) == 0
    assert len(store) == 3
    assert seed_kb.seed("http://127.0.0.1:8001", wait_s=0) == 0
    assert len(store) == 3 and "SEED_OK docs=3 chunks=21" in capsys.readouterr().out

    monkeypatch.setattr(seed_kb.requests, "post", lambda *a, **k: Resp({"status": "failed", "chunk_count": 0}))
    store.clear()
    assert seed_kb.seed("http://127.0.0.1:8001", wait_s=0) == 3
    assert seed_kb.seed("http://example.com", wait_s=0) == 2


def test_no_secrets_or_workstation_paths_committed():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    patterns = [re.compile(r"AKIA[0-9A-Z]{16}"), re.compile(r"[A-Za-z]:[\\/]+(Users|lavakumar)"), re.compile(r"\b\d{12}\b.*arn:aws")]
    for name in files:
        if name.endswith((".pdf", ".png", ".ico")) or name.startswith("tests/"):
            continue
        text = (ROOT / name).read_text(encoding="utf-8", errors="ignore") if (ROOT / name).exists() else ""
        for pattern in patterns:
            assert not pattern.search(text), (name, pattern.pattern)
    assert not any(f.startswith("data/") for f in files)
