# Design Document: Document Access Control

## Overview

This design adds group-based document access control to the existing FastAPI RAG application. The system currently has no authentication or authorization — all routes and documents are publicly accessible. This feature introduces:

1. A simple session-based login (user_id lookup, no password) as the mandatory entry point
2. Two built-in groups: Admin (full access) and Reader (chat only, restricted documents)
3. Group-level document permissions stored in SQLite
4. Retrieval-time filtering via ChromaDB `where` clause so readers only see permitted documents
5. Session middleware enforcing auth on every route except `/login`

The design preserves the existing architecture (FastAPI + Jinja2 templates, ChromaDB, MCP server) and layers access control on top with minimal disruption. The MCP server remains unauthenticated (it's a local backend tool server), while the main FastAPI app gets full session enforcement.

### Key Design Decisions

- **SQLite over extending metadata.json**: Access control data (users, groups, permissions) is relational in nature. SQLite provides ACID transactions, foreign keys, and efficient queries. The existing `metadata.json` continues to store document metadata as-is.
- **Cookie-based sessions via Starlette SessionMiddleware**: FastAPI is built on Starlette which provides `SessionMiddleware` with signed cookie sessions. This avoids adding a session store while keeping things simple. The session secret key is added to Settings.
- **Middleware + dependency hybrid**: A Starlette middleware handles the redirect/401 logic for unauthenticated requests. A FastAPI dependency (`get_current_user`) extracts the user from the session for use in route handlers.
- **ChromaDB `where` filter for access control**: ChromaDB's `query()` supports a `where` parameter for metadata filtering. We use `{"doc_id": {"$in": [...]}}` to restrict results to permitted documents. This is the most efficient approach — filtering happens at the vector DB level, not post-retrieval.
- **Admin auto-access on ingestion**: The `IngestionService` calls `AccessControlService.grant_admin_access(doc_id)` after successful ingestion, keeping the permission logic centralized.

## Architecture

```mermaid
graph TB
    subgraph Browser
        U[User]
    end

    subgraph FastAPI App
        SM[SessionMiddleware]
        LR[Login Router]
        AR[Admin Router]
        CR[Chat Router]
        UR[User Manager Router]
        
        SM --> LR
        SM --> AR
        SM --> CR
        SM --> UR
        
        ACS[AccessControlService]
        RS[RAGService]
        SS[StorageService]
        IS[IngestionService]
        
        AR --> ACS
        AR --> IS
        CR --> RS
        CR --> ACS
        UR --> ACS
        IS --> ACS
        RS --> SS
    end

    subgraph Storage
        SQLite[(SQLite DB<br/>data/access_control.db)]
        ChromaDB[(ChromaDB)]
        Meta[metadata.json]
    end

    U --> SM
    ACS --> SQLite
    RS --> ChromaDB
    SS --> Meta
    SS --> ChromaDB
```

### Request Flow

```mermaid
sequenceDiagram
    participant B as Browser
    participant MW as SessionMiddleware
    participant R as Router
    participant ACS as AccessControlService
    participant RAG as RAGService
    participant DB as SQLite

    B->>MW: GET /chat
    MW->>MW: Check session cookie
    alt No session
        MW-->>B: Redirect to /login
    else Valid session
        MW->>R: Forward request (user_id, group in scope)
        R->>ACS: get_allowed_doc_ids(group)
        ACS->>DB: SELECT doc_ids FROM permissions WHERE group=?
        DB-->>ACS: [doc_id_1, doc_id_2, ...]
        ACS-->>R: allowed_doc_ids
        R->>RAG: query(question, where={"doc_id": {"$in": allowed_doc_ids}})
        RAG-->>R: filtered results
        R-->>B: Response with answer + citations
    end
```

## Components and Interfaces

### 1. AccessControlService (`src/services/access_control.py`)

Central service for all user, group, and permission operations against SQLite.

```python
class AccessControlService:
    def __init__(self, db_path: str = "data/access_control.db") -> None: ...
    
    # Database initialization
    def init_db(self) -> None:
        """Create tables if not exist, seed Admin and Reader groups."""
    
    # User operations
    def create_user(self, user_id: str, group_name: str) -> dict: ...
    def get_user(self, user_id: str) -> dict | None: ...
    def list_users(self) -> list[dict]: ...
    def delete_user(self, user_id: str) -> bool: ...
    
    # Permission operations
    def grant_permission(self, group_name: str, doc_id: str) -> dict: ...
    def revoke_permission(self, group_name: str, doc_id: str) -> bool: ...
    def get_group_permissions(self, group_name: str) -> list[str]: ...
    def get_doc_permissions(self, doc_id: str) -> list[str]: ...
    def delete_doc_permissions(self, doc_id: str) -> int: ...
    
    # Convenience
    def grant_admin_access(self, doc_id: str) -> None:
        """Shortcut to grant Admin group access to a document."""
    def get_allowed_doc_ids(self, group_name: str) -> list[str]:
        """Returns list of doc_ids the group can access. Admin gets all."""
```

### 2. SessionMiddleware Configuration (`src/middleware.py`)

Uses Starlette's `SessionMiddleware` for signed cookie sessions plus a custom middleware for auth enforcement.

```python
class AuthEnforcementMiddleware(BaseHTTPMiddleware):
    """
    Checks every request for a valid session.
    - GET /login, POST /login: always allowed
    - /static/*: always allowed
    - API routes without session: return 401 JSON
    - Page routes without session: redirect to /login
    - Admin routes (/admin/*, /api/admin/*): require Admin group, else 403
    """
```

### 3. Auth Dependency (`src/dependencies.py`)

```python
def get_current_user(request: Request) -> dict:
    """Extract user_id and group from session. Raises HTTPException if missing."""

def require_admin(request: Request) -> dict:
    """Like get_current_user but also checks group == 'Admin'."""
```

### 4. Login Router (`src/routers/auth.py`)

New router handling login/logout.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/login` | Render login page |
| POST | `/login` | Validate user_id, set session, redirect |
| POST | `/logout` | Clear session, redirect to /login |

### 5. User Manager Router (added to `src/routers/admin.py`)

New endpoints for user CRUD, plus a new page route.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/admin/user-manager` | Render user manager page |
| GET | `/api/admin/users` | List all users |
| POST | `/api/admin/users` | Create user (user_id + group) |
| DELETE | `/api/admin/users/{user_id}` | Delete user |

### 6. Permission API (added to `src/routers/admin.py`)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/permissions/{group_name}` | Get group's permitted doc_ids |
| POST | `/api/admin/permissions` | Grant permission (group + doc_id) |
| DELETE | `/api/admin/permissions/{group_name}/{doc_id}` | Revoke permission |
| GET | `/api/admin/doc-permissions/{doc_id}` | Get groups with access to a doc |

### 7. Modified Components

- **`src/main.py`**: Add `SessionMiddleware` and `AuthEnforcementMiddleware`, initialize `AccessControlService` on startup
- **`src/routers/chat.py`**: Inject user session, pass `allowed_doc_ids` to RAG query
- **`src/routers/admin.py`**: Add user management and permission endpoints, cascade permission deletion on doc delete
- **`src/services/rag.py`**: Accept optional `where` filter in `query()` and `answer()` methods
- **`src/services/ingestion.py`**: Call `AccessControlService.grant_admin_access()` after successful ingestion
- **`src/config.py`**: Add `session_secret_key` and `access_control_db_path` settings
- **`templates/base.html`**: Conditionally show nav links based on group, add logout button
- **`templates/admin/dashboard.html`**: Add User Manager link
- **`templates/admin/kb_manager.html`**: Add permission toggle UI per document

### 8. New Templates

- **`templates/login.html`**: Login form with user_id input
- **`templates/admin/user_manager.html`**: User list + create form + delete buttons

## Data Models

### SQLite Schema (`data/access_control.db`)

```sql
CREATE TABLE IF NOT EXISTS groups (
    name TEXT PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS users (
    user_id TEXT PRIMARY KEY,
    group_name TEXT NOT NULL REFERENCES groups(name),
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS permissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    group_name TEXT NOT NULL REFERENCES groups(name),
    doc_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(group_name, doc_id)
);
```

On startup, the `AccessControlService.init_db()` method:
1. Creates the tables if they don't exist
2. Inserts `Admin` and `Reader` into the `groups` table (using `INSERT OR IGNORE`)
3. Creates a default `admin` user in the `Admin` group if no users exist

### Pydantic Schemas (`src/models/schemas.py` additions)

```python
class CreateUserRequest(BaseModel):
    user_id: str
    group_name: str  # "Admin" or "Reader"

class UserResponse(BaseModel):
    user_id: str
    group_name: str
    created_at: str

class GrantPermissionRequest(BaseModel):
    group_name: str
    doc_id: str

class PermissionResponse(BaseModel):
    group_name: str
    doc_id: str
    created_at: str
```

### Session Data Structure

Stored in a signed cookie via Starlette `SessionMiddleware`:

```python
request.session = {
    "user_id": "alice",
    "group": "Admin"
}
```

### Config Additions (`src/config.py`)

```python
session_secret_key: str = Field(default="change-me-in-production", alias="SESSION_SECRET_KEY")
access_control_db: str = Field(default="./data/access_control.db", alias="ACCESS_CONTROL_DB")
```


## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system — essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property 1: Login redirects to group-appropriate landing page

*For any* user that exists in the database with a known group membership, submitting their user_id to the login endpoint SHALL establish a session with the correct user_id and group, and redirect to `/admin` for Admin users or `/chat` for Reader users.

**Validates: Requirements 1.3**

### Property 2: Login with non-existent user_id is rejected

*For any* string that does not match an existing user_id in the database, submitting it to the login endpoint SHALL not establish a session and SHALL return an error indicating the user was not found.

**Validates: Requirements 1.4**

### Property 3: Unauthenticated requests to protected routes are rejected

*For any* route path that is not `GET /login` or `POST /login`, an unauthenticated request (no session cookie) SHALL be rejected — page routes receive a redirect to `/login`, and API routes receive an HTTP 401 response.

**Validates: Requirements 1.5, 9.1, 9.2, 9.3**

### Property 4: User CRUD round-trip

*For any* valid user_id and valid group name ("Admin" or "Reader"), creating the user and then listing all users SHALL include that user with the correct group. Subsequently deleting that user and listing again SHALL no longer include that user.

**Validates: Requirements 2.2, 2.4, 2.6, 2.7**

### Property 5: Duplicate user creation returns conflict

*For any* user_id that already exists in the database, attempting to create another user with the same user_id SHALL return an HTTP 409 response, and the original user record SHALL remain unchanged.

**Validates: Requirements 2.8**

### Property 6: Invalid group name is rejected

*For any* group name string that is not "Admin" or "Reader", attempting to create a user with that group SHALL return an HTTP 400 response, and no user record SHALL be created.

**Validates: Requirements 2.9**

### Property 7: Permission grant/revoke round-trip

*For any* valid group name and valid doc_id, granting permission and then querying the group's permissions SHALL include that doc_id. Subsequently revoking the permission and querying again SHALL no longer include that doc_id.

**Validates: Requirements 3.1, 3.2, 3.3**

### Property 8: Permission grant is idempotent

*For any* valid group name and doc_id, granting the same permission N times (N >= 1) SHALL result in exactly one permission record, and the response SHALL be successful each time.

**Validates: Requirements 3.6**

### Property 9: Ingestion auto-grants Admin and denies Reader

*For any* newly ingested document, the Admin group SHALL have a permission granting access to that document, and the Reader group SHALL NOT have any permission for that document.

**Validates: Requirements 4.1, 4.2**

### Property 10: Query results only contain authorized documents

*For any* user with a known set of allowed doc_ids, performing a RAG query with the access control filter SHALL return only chunks whose doc_id is in the allowed set. No chunk from an unauthorized document SHALL appear in the results, citations, or context_used.

**Validates: Requirements 5.2, 5.4**

### Property 11: Document deletion cascades to permissions

*For any* document that has one or more group permissions, deleting that document SHALL remove all permission entries referencing its doc_id. After deletion, querying permissions for any group SHALL not include that doc_id.

**Validates: Requirements 8.1**

### Property 12: Admin routes require Admin group

*For any* route path starting with `/admin` or `/api/admin`, a request authenticated as a Reader group user SHALL receive an HTTP 403 response.

**Validates: Requirements 9.4, 9.5**

### Property 13: Role-based route access

*For any* Admin group user, requests to `/admin/*`, `/chat`, and all API endpoints SHALL be allowed. *For any* Reader group user, only `/chat` and `POST /api/chat` SHALL be allowed; all other routes SHALL be denied.

**Validates: Requirements 9.6, 9.7**

### Property 14: Persistence round-trip

*For any* user creation or permission grant operation, once the API response is returned, opening a new SQLite connection and querying the database SHALL find the committed record.

**Validates: Requirements 7.3**

## Error Handling

### Authentication Errors

| Scenario | Response |
|----------|----------|
| No session cookie on page route | 302 redirect to `/login` |
| No session cookie on API route | 401 JSON `{"detail": "Not authenticated"}` |
| Reader accessing admin route | 403 JSON `{"detail": "Insufficient privileges"}` |
| Login with non-existent user_id | Re-render login page with error message |

### User Management Errors

| Scenario | Response |
|----------|----------|
| Create user with duplicate user_id | 409 JSON `{"detail": "User already exists"}` |
| Create user with invalid group | 400 JSON `{"detail": "Invalid group name. Must be Admin or Reader"}` |
| Delete non-existent user | 404 JSON `{"detail": "User not found"}` |

### Permission Errors

| Scenario | Response |
|----------|----------|
| Grant permission for non-existent group | 404 JSON `{"detail": "Group not found"}` |
| Grant permission for non-existent doc_id | 404 JSON `{"detail": "Document not found"}` |
| Revoke non-existent permission | 404 JSON `{"detail": "Permission not found"}` |

### Chat Errors

| Scenario | Response |
|----------|----------|
| User's group has no document permissions | 200 JSON with `{"answer": "No documents are accessible to your group.", "citations": [], "context_used": []}` |
| Empty question | 400 JSON `{"error": "Question is required"}` |

### Database Errors

| Scenario | Response |
|----------|----------|
| SQLite connection failure | 500 JSON `{"detail": "Database error"}` with logging |
| Schema migration failure on startup | Application fails to start with clear error log |

## Testing Strategy

### Property-Based Tests (using Hypothesis)

Each correctness property maps to a property-based test with minimum 100 iterations. The `hypothesis` library is used for Python property-based testing.

Tests target the `AccessControlService` directly (unit-level) and the FastAPI app via `TestClient` (integration-level).

**Configuration:**
- Library: `hypothesis` with `@given` decorator
- Minimum iterations: 100 (via `@settings(max_examples=100)`)
- Each test tagged with: `# Feature: document-access-control, Property {N}: {title}`

**Property test targets:**
- Properties 1-3: FastAPI TestClient with session manipulation
- Properties 4-6: AccessControlService unit tests with generated user_ids and group names
- Properties 7-8: AccessControlService unit tests with generated group/doc_id pairs
- Property 9: IngestionService with mocked RAG (verify AccessControlService calls)
- Property 10: RAGService.query() with mocked ChromaDB collection (verify `where` clause)
- Properties 11: AccessControlService unit tests with generated permission sets
- Properties 12-13: FastAPI TestClient with session manipulation
- Property 14: AccessControlService with separate DB connections

### Unit Tests (using pytest)

Example-based tests for specific scenarios and edge cases:

- Login page renders with correct form elements (1.1)
- Root path redirects to /login (1.2)
- Admin dashboard contains user manager link (2.1)
- User manager page has create form (2.3, 2.5)
- Permission grant with non-existent group returns 404 (3.4)
- Permission grant with non-existent doc_id returns 404 (3.5)
- Empty permission list returns "no documents accessible" message (5.3)
- KB manager shows permission toggles (6.1, 6.2, 6.3)
- Database file created at correct path (7.1)
- Schema initialization creates tables and seeds groups (7.2)

### Integration Tests

- Full login → chat flow with access filtering (end-to-end)
- Document ingestion → auto-permission → query flow
- Document deletion → permission cascade → query returns nothing
- MCP server operations remain unaffected by auth (MCP has no auth)
