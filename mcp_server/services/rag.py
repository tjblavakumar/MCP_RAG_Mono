import json
import logging
import uuid
from typing import Any, cast

from mcp_server.config import get_mcp_settings
from mcp_server.services.storage import StorageService

logger = logging.getLogger("rag_service")

# Shared progress tracker for embedding operations
embed_progress: dict[str, Any] = {"status": "idle", "current": 0, "total": 0, "label": ""}


def bedrock_credential_kwargs(settings: Any) -> dict[str, str]:
    """Explicit credentials only when both are set; otherwise boto3 uses its default chain (instance role)."""
    if settings.aws_access_key_id and settings.aws_secret_access_key:
        kwargs = {
            "aws_access_key_id": settings.aws_access_key_id,
            "aws_secret_access_key": settings.aws_secret_access_key,
        }
        if settings.aws_session_token:
            kwargs["aws_session_token"] = settings.aws_session_token
        return kwargs
    return {}


class RAGService:
    def __init__(self, storage: StorageService) -> None:
        self.settings = get_mcp_settings()
        self.storage = storage
        self.collection = storage.get_collection()
        self.provider = self.settings.llm_provider.lower()

        if self.provider == "openai":
            from openai import OpenAI
            logger.info("Initializing OpenAI client: chat=%s, embed=%s", self.settings.openai_chat_model, self.settings.openai_embedding_model)
            self.openai = OpenAI(api_key=self.settings.openai_api_key)
        else:
            import boto3
            logger.info("Initializing Bedrock client: region=%s, embed=%s", self.settings.aws_region, self.settings.bedrock_embedding_model)
            from botocore.config import Config

            self.bedrock = boto3.client(
                "bedrock-runtime",
                region_name=self.settings.aws_region,
                config=Config(retries={"max_attempts": 8, "mode": "adaptive"}, read_timeout=120),
                **bedrock_credential_kwargs(self.settings),
            )
        logger.info("LLM provider ready: %s", self.provider)

    def _chat(self, system_prompt: str, user_prompt: str, temperature: float = 0.1) -> str:
        if self.provider == "openai":
            completion = self.openai.chat.completions.create(
                model=self.settings.openai_chat_model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=temperature,
            )
            return completion.choices[0].message.content or ""
        else:
            response = self.bedrock.converse(
                modelId=self.settings.bedrock_chat_model,
                system=[{"text": system_prompt}],
                messages=[{"role": "user", "content": [{"text": user_prompt}]}],
                inferenceConfig={"temperature": temperature},
            )
            return response["output"]["message"]["content"][0]["text"]

    def _embed_texts(self, texts: list[str]) -> list[list[float]]:
        total = len(texts)
        model_name = self.settings.openai_embedding_model if self.provider == "openai" else self.settings.bedrock_embedding_model
        logger.info("Embedding %d text(s) with %s model=%s", total, self.provider, model_name)
        embed_progress["status"] = "running"
        embed_progress["current"] = 0
        embed_progress["total"] = total
        embed_progress["label"] = f"Embedding 0/{total} chunks..."

        if self.provider == "openai":
            return self._embed_texts_openai(texts, total)
        return self._embed_texts_bedrock(texts, total)

    def _embed_texts_openai(self, texts: list[str], total: int) -> list[list[float]]:
        embeddings: list[list[float]] = []
        batch_size = 100
        for start in range(0, total, batch_size):
            batch = texts[start:start + batch_size]
            try:
                response = self.openai.embeddings.create(
                    model=self.settings.openai_embedding_model, input=batch,
                )
                for item in response.data:
                    embeddings.append(item.embedding)
                done = min(start + batch_size, total)
                embed_progress["current"] = done
                embed_progress["label"] = f"Embedding {done}/{total} chunks..."
                logger.info("Embedding progress: %d/%d (%.0f%%)", done, total, done / total * 100)
            except Exception as exc:
                embed_progress["status"] = "error"
                embed_progress["label"] = f"Failed at chunk {start + 1}/{total}"
                logger.error("!!! Embedding failed at batch starting %d: %s", start, exc)
                raise
        embed_progress["status"] = "done"
        embed_progress["label"] = f"Embedding complete: {total} chunks"
        return embeddings

    def _embed_texts_bedrock(self, texts: list[str], total: int) -> list[list[float]]:
        embeddings: list[list[float]] = []
        for i, text in enumerate(texts):
            try:
                body = json.dumps({"inputText": text})
                response = self.bedrock.invoke_model(
                    modelId=self.settings.bedrock_embedding_model,
                    contentType="application/json",
                    accept="application/json",
                    body=body,
                )
                result = json.loads(response["body"].read())
                embeddings.append(result["embedding"])
                embed_progress["current"] = i + 1
                embed_progress["label"] = f"Embedding {i + 1}/{total} chunks..."
                if (i + 1) % 50 == 0 or (i + 1) == total:
                    logger.info("Embedding progress: %d/%d (%.0f%%)", i + 1, total, (i + 1) / total * 100)
            except Exception as exc:
                embed_progress["status"] = "error"
                embed_progress["label"] = f"Failed at chunk {i + 1}/{total}"
                logger.error("!!! Embedding failed for chunk %d/%d: %s", i + 1, total, exc)
                raise
        embed_progress["status"] = "done"
        embed_progress["label"] = f"Embedding complete: {total} chunks"
        logger.info("Embedding complete: %d vectors", len(embeddings))
        return embeddings

    def add_document_chunks(self, doc_id: str, doc_name: str, file_type: str, chunks: list[dict[str, Any]]) -> None:
        ids: list[str] = []
        texts: list[str] = []
        metadatas: list[dict[str, Any]] = []

        for chunk in chunks:
            chunk_id = str(uuid.uuid4())
            ids.append(chunk_id)
            texts.append(chunk["text"])
            metadatas.append(
                {
                    "chunk_id": chunk_id,
                    "doc_id": doc_id,
                    "doc_name": doc_name,
                    "file_type": file_type,
                    "page_number": chunk.get("page_number") or -1,
                    "chunk_index": chunk.get("chunk_index", 0),
                    "section": chunk.get("section", ""),
                }
            )

        embeddings = self._embed_texts(texts)
        self.collection.add(
            ids=ids,
            documents=texts,
            embeddings=cast(Any, embeddings),
            metadatas=cast(Any, metadatas),
        )

    def query(self, question: str, top_k: int, doc_ids: list[str] | None = None) -> list[dict[str, Any]]:
        query_embedding = self._embed_texts([question])[0]
        where_filter = {"doc_id": {"$in": doc_ids}} if doc_ids else None
        result = self.collection.query(query_embeddings=[query_embedding], n_results=top_k, where=where_filter)

        docs_raw = result.get("documents") or [[]]
        metadatas_raw = result.get("metadatas") or [[]]
        ids_raw = result.get("ids") or [[]]
        distances_raw = result.get("distances") or [[]]

        docs = docs_raw[0] if docs_raw else []
        metadatas = metadatas_raw[0] if metadatas_raw else []
        ids = ids_raw[0] if ids_raw else []
        distances = distances_raw[0] if distances_raw else []

        matches: list[dict[str, Any]] = []
        for idx, text in enumerate(docs):
            metadata = metadatas[idx] if idx < len(metadatas) else {}
            matches.append(
                {
                    "chunk_id": ids[idx] if idx < len(ids) else "",
                    "text": text,
                    "metadata": metadata,
                    "distance": distances[idx] if idx < len(distances) else None,
                }
            )
        return matches

    def answer(self, question: str, top_k: int, doc_ids: list[str] | None = None) -> dict[str, Any]:
        matches = self._retrieve_for_question(question, top_k, doc_ids=doc_ids)
        context_lines: list[str] = []
        citations: list[dict[str, Any]] = []

        for item in matches:
            metadata = item.get("metadata", {})
            doc_name = metadata.get("doc_name", "Unknown")
            page = metadata.get("page_number", -1)
            chunk_id = metadata.get("chunk_id", item.get("chunk_id", ""))
            doc_id = metadata.get("doc_id", "")
            page_label = f"page {page}" if isinstance(page, int) and page >= 1 else "page unknown"
            context_lines.append(f"Source: {doc_name} ({page_label})\n{item['text']}")
            citations.append(
                {
                    "doc_id": str(doc_id),
                    "doc_name": str(doc_name),
                    "chunk_id": str(chunk_id),
                    "page_number": page if isinstance(page, int) and page >= 1 else None,
                }
            )

        context_block = "\n\n---\n\n".join(context_lines) if context_lines else "No relevant context found."
        prompt = (
            "You are a helpful assistant that answers questions using the provided context. "
            "Synthesize information from multiple context sections when needed. "
            "If the context contains partial information, use what is available to give the best possible answer. "
            "Only say the context is insufficient if there is truly no relevant information at all."
            "\n\nContext:\n"
            f"{context_block}\n\n"
            f"Question: {question}"
        )

        answer_text = self._chat(
            system_prompt="Answer using the provided context. Synthesize across multiple sources when needed. Be thorough but concise.",
            user_prompt=prompt,
            temperature=0.1,
        )

        return {
            "answer": answer_text,
            "citations": citations,
            "context_used": matches,
        }

    def answer_structured(self, question: str, top_k: int, doc_ids: list[str] | None = None) -> dict[str, Any]:
        """Generate a structured RAG response with confidence, sources, and follow-up suggestions."""
        matches = self._retrieve_for_question(question, top_k, doc_ids=doc_ids)

        if not matches:
            return {
                "answer": "No relevant information was found in the knowledge base for your question.",
                "confidence": "low",
                "sources": [],
                "follow_up_suggestions": [],
                "citations": [],
                "context_used": [],
            }

        context_lines: list[str] = []
        citations: list[dict[str, Any]] = []
        source_refs: list[str] = []

        for i, item in enumerate(matches):
            metadata = item.get("metadata", {})
            doc_name = metadata.get("doc_name", "Unknown")
            page = metadata.get("page_number", -1)
            chunk_id = metadata.get("chunk_id", item.get("chunk_id", ""))
            doc_id = metadata.get("doc_id", "")
            page_label = f"page {page}" if isinstance(page, int) and page >= 1 else "page unknown"
            source_ref = f"[Source {i + 1}: {doc_name}, {page_label}]"
            source_refs.append(source_ref)
            context_lines.append(f"{source_ref}\n{item['text']}")
            citations.append(
                {
                    "doc_id": str(doc_id),
                    "doc_name": str(doc_name),
                    "chunk_id": str(chunk_id),
                    "page_number": page if isinstance(page, int) and page >= 1 else None,
                }
            )

        context_block = "\n\n---\n\n".join(context_lines)

        system_prompt = STRUCTURED_SYSTEM_PROMPT
        user_prompt = STRUCTURED_USER_PROMPT.format(
            context_block=context_block,
            question=question,
        )

        raw_response = self._chat(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=0.1,
        )

        structured = self._parse_structured_response(raw_response)

        return {
            "answer": structured.get("answer", raw_response),
            "confidence": structured.get("confidence", "medium"),
            "sources": structured.get("sources", []),
            "follow_up_suggestions": structured.get("follow_up_suggestions", []),
            "citations": citations,
            "context_used": matches,
        }

    def _parse_structured_response(self, raw: str) -> dict[str, Any]:
        """Parse the LLM's structured JSON response, falling back gracefully."""
        cleaned = raw.strip()
        
        # Remove markdown code fences
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        elif cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        # Try to parse the cleaned response
        try:
            parsed = json.loads(cleaned)
            if isinstance(parsed, dict):
                return parsed
        except (json.JSONDecodeError, ValueError):
            pass

        # Try to find JSON object in the text
        # Look for the first { and last } to extract JSON
        start_idx = cleaned.find('{')
        end_idx = cleaned.rfind('}')
        if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
            try:
                json_str = cleaned[start_idx:end_idx + 1]
                parsed = json.loads(json_str)
                if isinstance(parsed, dict):
                    return parsed
            except (json.JSONDecodeError, ValueError):
                pass

        # Fallback: return the raw text as the answer
        return {"answer": raw, "confidence": "medium", "sources": [], "follow_up_suggestions": []}

    def _retrieve_for_question(self, question: str, top_k: int, doc_ids: list[str] | None = None) -> list[dict[str, Any]]:
        sub_queries = self._decompose_question(question)
        if len(sub_queries) <= 1:
            return self.query(question, top_k, doc_ids=doc_ids)

        seen_ids: set[str] = set()
        all_matches: list[dict[str, Any]] = []
        per_query_k = max(top_k // len(sub_queries), 3)

        for sq in sub_queries:
            results = self.query(sq, per_query_k, doc_ids=doc_ids)
            for match in results:
                cid = match.get("chunk_id", "")
                if cid not in seen_ids:
                    seen_ids.add(cid)
                    all_matches.append(match)

        all_matches.sort(key=lambda m: m.get("distance") or float("inf"))
        return all_matches[:top_k]

    def _decompose_question(self, question: str) -> list[str]:
        q_lower = question.lower()
        compare_keywords = ["compare", "comparison", "versus", "vs", "difference between", "differ"]
        if not any(kw in q_lower for kw in compare_keywords):
            return [question]

        try:
            raw = self._chat(
                system_prompt="You decompose questions into sub-queries for document retrieval. Return ONLY a JSON array of strings, nothing else.",
                user_prompt=f"Break this comparison question into 2-3 focused sub-queries that would each retrieve relevant document chunks. Return a JSON array of strings.\n\nQuestion: {question}",
                temperature=0.0,
            ).strip()
            sub_queries = json.loads(raw)
            if isinstance(sub_queries, list) and all(isinstance(s, str) for s in sub_queries):
                return sub_queries + [question]
        except Exception:
            pass
        return [question]

    def delete_document(self, doc_id: str) -> int:
        items = self.collection.get(where={"doc_id": doc_id})
        ids = items.get("ids", [])
        if ids:
            self.collection.delete(ids=ids)
        return len(ids)


# ── Prompt Templates ────────────────────────────────────────────────

STRUCTURED_SYSTEM_PROMPT = """\
You are a knowledge base assistant. Answer questions using ONLY the provided context.
You MUST respond with a valid JSON object (no markdown fences, no extra text) in this exact format:

{
  "answer": "Your detailed answer here. Reference sources as [Source N] inline.",
  "confidence": "high|medium|low",
  "sources": [
    {
      "source_ref": "[Source 1: document_name, page N]",
      "relevant_excerpt": "Brief key excerpt from this source that supports your answer"
    }
  ],
  "follow_up_suggestions": [
    "A natural follow-up question the user might ask",
    "Another related question"
  ]
}

Rules:
- "confidence": "high" if the context directly and fully answers the question, "medium" if partially, "low" if the context is only tangentially related.
- "sources": include only the sources you actually used. Each entry must have the source_ref label and a brief excerpt.
- "follow_up_suggestions": provide 1-3 natural follow-up questions based on the context and topic.
- If the context has no relevant information, set answer to explain that, confidence to "low", sources to [], and still suggest follow-ups.
- Synthesize across multiple sources when needed. Be thorough but concise."""

STRUCTURED_USER_PROMPT = """\
Context:
{context_block}

Question: {question}

Respond with a JSON object only."""
