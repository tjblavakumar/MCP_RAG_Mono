import csv
import hashlib
import io
import uuid
from pathlib import Path
from typing import Any

import requests
from pypdf import PdfReader

from mcp_server.config import get_mcp_settings
from mcp_server.services.rag import RAGService
from mcp_server.services.storage import StorageService


class IngestionService:
    def __init__(self, storage: StorageService, rag: RAGService) -> None:
        self.settings = get_mcp_settings()
        self.storage = storage
        self.rag = rag

    def ingest_from_url(self, href: str, doc_name: str) -> dict[str, Any]:
        response = requests.get(href, timeout=30)
        response.raise_for_status()

        suffix = ".pdf" if href.lower().endswith(".pdf") else ".csv"
        file_path = self._write_upload_temp(response.content, suffix)
        try:
            return self.ingest_file(file_path=file_path, doc_name=doc_name, source_url=href)
        finally:
            if file_path.exists():
                file_path.unlink(missing_ok=True)

    def ingest_file(self, file_path: Path, doc_name: str, source_url: str | None = None) -> dict[str, Any]:
        file_bytes = file_path.read_bytes()
        file_hash = self._sha256(file_bytes)

        for existing in self.storage.list_documents():
            if existing.get("file_hash") == file_hash:
                return {
                    "doc_id": existing["doc_id"],
                    "name": existing["name"],
                    "file_type": existing["file_type"],
                    "chunk_count": existing["chunk_count"],
                    "status": "skipped_duplicate",
                    "error": None,
                }

        file_type = "pdf" if file_path.suffix.lower() == ".pdf" else "csv"
        doc_id = str(uuid.uuid4())
        chunks = self._extract_chunks(file_path, file_type)

        if not chunks:
            return {
                "doc_id": doc_id,
                "name": doc_name,
                "file_type": file_type,
                "chunk_count": 0,
                "status": "failed",
                "error": "No extractable content found",
            }

        self.rag.add_document_chunks(doc_id=doc_id, doc_name=doc_name, file_type=file_type, chunks=chunks)
        record = {
            "doc_id": doc_id,
            "name": doc_name,
            "file_type": file_type,
            "source_url": source_url,
            "source_file_path": str(file_path),
            "ingested_at": self.storage.now_iso(),
            "chunk_count": len(chunks),
            "file_hash": file_hash,
        }
        self.storage.save_document_record(record)

        return {
            "doc_id": doc_id,
            "name": doc_name,
            "file_type": file_type,
            "chunk_count": len(chunks),
            "status": "success",
            "error": None,
        }

    def _write_upload_temp(self, payload: bytes, suffix: str) -> Path:
        temp_name = f"{uuid.uuid4()}{suffix}"
        temp_path = self.settings.upload_path / temp_name
        temp_path.write_bytes(payload)
        return temp_path

    def _extract_chunks(self, file_path: Path, file_type: str) -> list[dict[str, Any]]:
        if file_type == "pdf":
            return self._extract_pdf_chunks(file_path)
        return self._extract_csv_chunks(file_path)

    def _extract_pdf_chunks(self, file_path: Path) -> list[dict[str, Any]]:
        reader = PdfReader(str(file_path))
        chunks: list[dict[str, Any]] = []

        for page_number, page in enumerate(reader.pages, start=1):
            text = (page.extract_text() or "").strip()
            if not text:
                continue
            for idx, part in enumerate(self._chunk_text(text, size=1400, overlap=200)):
                chunks.append(
                    {
                        "text": part,
                        "page_number": page_number,
                        "chunk_index": len(chunks),
                        "section": f"page_{page_number}_part_{idx+1}",
                    }
                )

        return chunks

    def _extract_csv_chunks(self, file_path: Path) -> list[dict[str, Any]]:
        raw = file_path.read_bytes()
        text = raw.decode("utf-8", errors="replace")
        rows = list(csv.DictReader(io.StringIO(text)))

        chunks: list[dict[str, Any]] = []
        for idx, row in enumerate(rows):
            line = "; ".join([f"{key}: {value}" for key, value in row.items()])
            if not line.strip():
                continue
            chunks.append(
                {
                    "text": line,
                    "page_number": None,
                    "chunk_index": idx,
                    "section": f"row_{idx+1}",
                }
            )

        return chunks

    def _chunk_text(self, text: str, size: int, overlap: int) -> list[str]:
        if len(text) <= size:
            return [text]

        parts: list[str] = []
        start = 0
        while start < len(text):
            end = min(start + size, len(text))
            parts.append(text[start:end])
            if end == len(text):
                break
            start = max(end - overlap, start + 1)
        return parts

    def _sha256(self, data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()
