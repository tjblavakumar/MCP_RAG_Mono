import json
from datetime import datetime, timezone
from typing import Any

import chromadb
from chromadb.config import Settings as ChromaSettings

from mcp_server.config import get_mcp_settings


class StorageService:
    def __init__(self) -> None:
        self.settings = get_mcp_settings()
        self.settings.chroma_path.mkdir(parents=True, exist_ok=True)
        self.settings.upload_path.mkdir(parents=True, exist_ok=True)
        self.settings.metadata_path.parent.mkdir(parents=True, exist_ok=True)

        if not self.settings.metadata_path.exists():
            self.settings.metadata_path.write_text(json.dumps({"documents": []}, indent=2), encoding="utf-8")

        self.chroma_client = chromadb.PersistentClient(
            path=str(self.settings.chroma_path),
            settings=ChromaSettings(
                anonymized_telemetry=False,
            ),
        )
        self.collection = self.chroma_client.get_or_create_collection(name="kb_default")

    def get_collection(self):
        return self.collection

    def _read_metadata(self) -> dict[str, Any]:
        raw = self.settings.metadata_path.read_text(encoding="utf-8")
        return json.loads(raw)

    def _write_metadata(self, data: dict[str, Any]) -> None:
        self.settings.metadata_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    def list_documents(self) -> list[dict[str, Any]]:
        return self._read_metadata().get("documents", [])

    def save_document_record(self, record: dict[str, Any]) -> None:
        data = self._read_metadata()
        data.setdefault("documents", []).append(record)
        self._write_metadata(data)

    def delete_document_record(self, doc_id: str) -> bool:
        data = self._read_metadata()
        docs = data.get("documents", [])
        filtered = [doc for doc in docs if doc.get("doc_id") != doc_id]
        changed = len(filtered) != len(docs)
        data["documents"] = filtered
        if changed:
            self._write_metadata(data)
        return changed

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        for doc in self.list_documents():
            if doc.get("doc_id") == doc_id:
                return doc
        return None

    def now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat()
