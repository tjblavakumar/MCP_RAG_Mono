# Local MCP RAG Assistant

Monorepo containing two independent packages:

1. **`mcp_server/`** — Reusable knowledge-base server with MCP tool endpoints **and** a REST API. Handles document ingestion, vector storage (ChromaDB), RAG retrieval, and LLM chat with structured responses.
2. **`web_app/`** — Web UI that consumes the MCP server exclusively over HTTP. Handles login, admin dashboard, group-based access control, and chat rendering.

## Features

- **Structured responses** — LLM answers include `confidence`, `sources` (with excerpts), and `follow_up_suggestions` in a consistent JSON schema.
- **REST API** — `GET /documents`, `POST /query`, `POST /chat`, `POST /documents/ingest/url`, etc. alongside existing MCP tool endpoints.
- **Question decomposition** — Comparison queries are automatically split into sub-queries for better retrieval.
- Admin URL discovery for direct PDF/CSV links on a page.
- Admin ingestion from URL-selected files.
- Admin local file upload ingestion (PDF/CSV).
- Upload and ingestion progress indicators in UI.
- KB document list and delete.
- MCP validation page for server health and tool manifest.
- Chat endpoint that queries KB and returns user-friendly citations.
- Group-based access control (Admin / Reader groups).
- User ID login with an optional shared password (`WEB_APP_PASSWORD`).
- Document-level permission management from KB Manager page.
- Admin users automatically get access to all newly ingested documents.
- Reader users only see documents explicitly granted to their group.
- Retrieval-time filtering via ChromaDB — restricted content never reaches the LLM.
- User management page for creating/deleting users and assigning groups.

## Architecture

```
┌─────────────────────────────┐         ┌─────────────────────────────┐
│         web_app/            │  HTTP   │       mcp_server/           │
│  (FastAPI :8002)            │────────▶│  (FastAPI :8001)            │
│                             │         │                             │
│  • Login / sessions         │         │  • ChromaDB vector store    │
│  • Admin dashboard          │         │  • RAG retrieval + LLM      │
│  • Chat UI                  │         │  • Document ingestion       │
│  • ACL (SQLite)             │         │  • Structured responses     │
│  • MCP HTTP client          │         │  • REST + MCP tool API      │
└─────────────────────────────┘         └─────────────────────────────┘
```

The web app has **zero direct imports** from the MCP server — all communication is via HTTP.

## Tech stack

- FastAPI + Jinja2 templates (web app)
- FastAPI (MCP server)
- ChromaDB (local persistent vector store)
- SQLite (access control: users, groups, permissions)
- OpenAI or AWS Bedrock for embeddings and chat
- Python venv + pip

## Setup

1. Create and activate virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
```

2. Install dependencies:

```bash
# Install everything (both packages):
pip install --no-cache-dir -r requirements.txt --only-binary=:all:

# Or install individually:
pip install --no-cache-dir -r mcp_server/requirements.txt --only-binary=:all:
pip install --no-cache-dir -r web_app/requirements.txt --only-binary=:all:
```

3. Configure environment:

```bash
cp .env.example .env
```

4. Edit `.env` and set your LLM provider credentials (`OPENAI_API_KEY` or AWS credentials).

5. Optionally set `SESSION_SECRET_KEY` in `.env` (defaults to `change-me-in-production`).

## Run

Start the MCP server in terminal 1:

```bash
uvicorn mcp_server.server:app --host 127.0.0.1 --port 8001 --reload
```

Start the web app in terminal 2:

```bash
uvicorn web_app.main:app --host 127.0.0.1 --port 8002 --reload
```

Open the app at http://127.0.0.1:8002 — you'll be redirected to the login page.

## REST API (MCP Server)

The MCP server exposes these REST endpoints on port 8001:

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/documents` | List all documents |
| `GET` | `/documents/{doc_id}` | Get document details |
| `POST` | `/documents/ingest/url` | Ingest from URL |
| `POST` | `/documents/ingest/file` | Ingest local file |
| `DELETE` | `/documents/{doc_id}` | Delete document |
| `POST` | `/query` | Vector search (raw chunks) |
| `POST` | `/chat` | RAG chat (plain or structured) |
| `POST` | `/extract-links` | Extract PDF/CSV links from URL |
| `GET` | `/health` | Health check |
| `GET` | `/progress` | Embedding progress |

### Structured chat response

`POST /chat` with `"structured": true` returns:

```json
{
  "answer": "...",
  "confidence": "high|medium|low",
  "sources": [
    {"source_ref": "[Source 1: doc, page 3]", "relevant_excerpt": "..."}
  ],
  "follow_up_suggestions": ["...", "..."],
  "citations": ["..."],
  "context_used": ["..."]
}
```

## Access Control

The web app uses a group-based access control system:

- **Admin group**: Full access — can ingest/delete documents, manage users, manage permissions, and chat with all documents.
- **Reader group**: Chat only — can only query documents that an admin has explicitly granted access to.

Access control lives entirely in the web app. The MCP server is permission-unaware — the web app filters document IDs before calling the MCP server.

### Default user

On first startup, a default `admin` user is created in the Admin group. Log in with user ID `admin`.

### Managing users

1. Log in as an admin user.
2. Go to Admin Dashboard → User Manager.
3. Create new users and assign them to Admin or Reader group.

### Managing document permissions

1. Go to Admin Dashboard → KB Manager.
2. Each document shows a Reader checkbox — toggle it to grant/revoke Reader group access.
3. Admin group always has access to all documents (indicated by a green checkmark).

### How filtering works

When a user asks a question, the web app:
1. **Admin users**: Fetches all document IDs from the MCP server (no permission checks needed).
2. **Reader users**: Looks up explicitly granted document permissions from SQLite.
3. Sends the allowed `doc_ids` to the MCP server's `/chat` endpoint.
4. The MCP server applies a ChromaDB `where` filter so only permitted chunks are retrieved.
5. Restricted content never reaches the LLM.

## Use from Mahalo (real MCP endpoint)

`mcp_server` also serves a real MCP endpoint at `POST /mcp` (official MCP Python SDK, Streamable HTTP, stateless JSON).
It publishes **read-only tools only**: `kb_list_docs`, `kb_query`, `kb_chat_structured`, `kb_health`. Ingest, delete
and link extraction stay in YODA's own UI and REST API and are never MCP tools.

- Every `/mcp` and `/kb/status` request needs the header `X-Yoda-Key: <key>` (or `X-Yoda-Key: Bearer <key>`, the form
  AgentCore Gateway sends). The key is read from the `MCP_API_KEY` environment variable. When it is not set the
  endpoint answers 503 (fails closed). A wrong or missing key gets 401.
- `GET /kb/status` returns document and chunk counts and the tool list (used by Mahalo's Connections page).
- The REST endpoints (ingest, delete) have no authentication: never publish port 8001. Put a proxy in front that
  forwards only `/mcp` and `/kb/status` to `mcp_server`.
- Embeddings and chat use AWS Bedrock (`amazon.titan-embed-text-v2:0`, `us.anthropic.claude-haiku-4-5-20251001-v1:0`).
  With no `AWS_ACCESS_KEY_ID` set, boto3 uses its default chain (for example the EC2 instance role). No OpenAI key is needed.

## Web UI password

Set `WEB_APP_PASSWORD` (or `WEB_APP_PASSWORD_FILE`, a path to a file holding it) to require a password on the login
page, and set `SESSION_SECRET_KEY` to a random value (the app refuses to start with the default secret when a password
is set). One shared password applies to every user id. With neither variable set the login asks for a user id only
(local development). Never commit a real password.

## Docker

```bash
export MCP_API_KEY=... WEB_APP_PASSWORD=... SESSION_SECRET_KEY=...
docker compose build            # builds for the host architecture (arm64 or amd64)
docker compose up -d
docker compose exec mcp_server python -m seed.seed_kb   # load the demo documents (see seed/README.md)
```

`mcp_server` is published on 127.0.0.1 only; the web UI is on port 8002.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Notes

- URL discovery scans only direct links present in the page HTML.
- The MCP server's REST API has no authentication — it's a local backend tool server. Only `/mcp` and `/kb/status` are key-protected.
- Access control data is stored in `data/access_control.db` (SQLite).
- **Admin group** has automatic access to all documents without requiring explicit permissions.
- **Reader group** requires explicit permission grants for each document (managed via KB Manager).
