from pathlib import Path
from typing import Any

from mcp_server.config import get_mcp_settings
from mcp_server.services.ingestion import IngestionService
from mcp_server.services.rag import RAGService
from mcp_server.services.storage import StorageService

settings = get_mcp_settings()
storage = StorageService()
rag = RAGService(storage=storage)
ingestion = IngestionService(storage=storage, rag=rag)


def kb_ingest_url(href: str, doc_name: str) -> dict[str, Any]:
    return ingestion.ingest_from_url(href=href, doc_name=doc_name)


def kb_ingest_local(file_path: str, doc_name: str) -> dict[str, Any]:
    return ingestion.ingest_file(file_path=Path(file_path), doc_name=doc_name)


def kb_list_docs() -> dict[str, Any]:
    docs = storage.list_documents()
    return {"documents": docs, "count": len(docs)}


def kb_delete_doc(doc_id: str) -> dict[str, Any]:
    deleted_chunks = rag.delete_document(doc_id=doc_id)
    deleted_doc = storage.delete_document_record(doc_id=doc_id)
    return {
        "doc_id": doc_id,
        "deleted_document": deleted_doc,
        "deleted_chunks": deleted_chunks,
        "status": "deleted" if deleted_doc else "not_found",
    }


def kb_query(question: str, top_k: int = 5, doc_ids: list[str] | None = None) -> dict[str, Any]:
    matches = rag.query(question=question, top_k=top_k, doc_ids=doc_ids)
    return {"matches": matches, "count": len(matches)}


def kb_chat(question: str, top_k: int = 10, doc_ids: list[str] | None = None) -> dict[str, Any]:
    return rag.answer(question=question, top_k=top_k, doc_ids=doc_ids)


def kb_chat_structured(question: str, top_k: int = 10, doc_ids: list[str] | None = None) -> dict[str, Any]:
    return rag.answer_structured(question=question, top_k=top_k, doc_ids=doc_ids)


def kb_health() -> dict[str, Any]:
    docs = storage.list_documents()
    collection_count = storage.get_collection().count()
    return {
        "ok": True,
        "document_count": len(docs),
        "chunk_count": collection_count,
        "embedding_model": rag.settings.bedrock_embedding_model if rag.provider == "bedrock" else rag.settings.openai_embedding_model,
        "llm_provider": rag.provider,
    }
