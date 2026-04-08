# Implementation Plan: Document Access Control

## Overview

Add group-based document access control to the FastAPI RAG application. Implementation proceeds bottom-up: data layer (SQLite + AccessControlService), then config/schemas, then middleware/auth, then UI and route modifications, and finally wiring ingestion and chat with access filtering.

## Tasks

- [x] 1. Create AccessControlService and SQLite data layer
  - [x] 1.1 Create `src/services/access_control.py` with `AccessControlService` class
    - Implement `__init__` accepting `db_path` parameter, defaulting to `data/access_control.db`
    - Implement `init_db()`: create `groups`, `users`, `permissions` tables (CREATE IF NOT EXISTS), seed Admin/Reader groups with INSERT OR IGNORE, create default `admin` user in Admin group if no users exist
    - Implement user CRUD: `create_user(user_id, group_name)`, `get_user(user_id)`, `list_users()`, `delete_user(user_id)`
    - Implement permission operations: `grant_permission(group_name, doc_id)`, `revoke_permission(group_name, doc_id)`, `get_group_permissions(group_name)`, `get_doc_permissions(doc_id)`, `delete_doc_permissions(doc_id)`
    - Implement `grant_admin_access(doc_id)` convenience method
    - Implement `get_allowed_doc_ids(group_name)` — Admin group returns all doc_ids from permissions table
    - All write operations must commit before returning
    - _Requirements: 7.1, 7.2, 7.3_

  - [ ]* 1.2 Write property test: User CRUD round-trip (Property 4)
    - **Property 4: User CRUD round-trip**
    - Use Hypothesis to generate valid user_id strings and group names from {"Admin", "Reader"}
    - Verify create → list includes user → delete → list excludes user
    - **Validates: Requirements 2.2, 2.4, 2.6, 2.7**

  - [ ]* 1.3 Write property test: Duplicate user creation returns conflict (Property 5)
    - **Property 5: Duplicate user creation returns conflict**
    - Create a user, then attempt to create again with same user_id; verify conflict error and original record unchanged
    - **Validates: Requirements 2.8**

  - [ ]* 1.4 Write property test: Invalid group name is rejected (Property 6)
    - **Property 6: Invalid group name is rejected**
    - Generate group names that are not "Admin" or "Reader"; verify creation fails and no user record exists
    - **Validates: Requirements 2.9**

  - [ ]* 1.5 Write property test: Permission grant/revoke round-trip (Property 7)
    - **Property 7: Permission grant/revoke round-trip**
    - Generate group name and doc_id; grant → verify in list → revoke → verify not in list
    - **Validates: Requirements 3.1, 3.2, 3.3**

  - [ ]* 1.6 Write property test: Permission grant is idempotent (Property 8)
    - **Property 8: Permission grant is idempotent**
    - Grant same permission N times; verify exactly one record exists
    - **Validates: Requirements 3.6**

  - [ ]* 1.7 Write property test: Document deletion cascades to permissions (Property 11)
    - **Property 11: Document deletion cascades to permissions**
    - Create permissions for multiple groups on a doc_id, call delete_doc_permissions, verify all removed
    - **Validates: Requirements 8.1**

  - [ ]* 1.8 Write property test: Persistence round-trip (Property 14)
    - **Property 14: Persistence round-trip**
    - After create_user or grant_permission, open a new SQLite connection and verify the record is committed
    - **Validates: Requirements 7.3**

- [x] 2. Add config and schema additions
  - [x] 2.1 Add `session_secret_key` and `access_control_db` fields to `Settings` in `src/config.py`
    - `session_secret_key: str = Field(default="change-me-in-production", alias="SESSION_SECRET_KEY")`
    - `access_control_db: str = Field(default="./data/access_control.db", alias="ACCESS_CONTROL_DB")`
    - Add an `access_control_db_path` property returning `Path(self.access_control_db)`
    - _Requirements: 7.1_

  - [x] 2.2 Add Pydantic schemas to `src/models/schemas.py`
    - Add `CreateUserRequest(user_id: str, group_name: str)`
    - Add `UserResponse(user_id: str, group_name: str, created_at: str)`
    - Add `GrantPermissionRequest(group_name: str, doc_id: str)`
    - Add `PermissionResponse(group_name: str, doc_id: str, created_at: str)`
    - _Requirements: 2.4, 3.1_

- [x] 3. Implement session middleware and auth enforcement
  - [x] 3.1 Create `src/middleware.py` with `AuthEnforcementMiddleware`
    - Subclass `BaseHTTPMiddleware`
    - Allow `GET /login`, `POST /login`, and `/static/*` without session
    - For unauthenticated page routes: redirect to `/login`
    - For unauthenticated API routes: return 401 JSON
    - For admin routes (`/admin/*`, `/api/admin/*`): verify session group is Admin, else return 403
    - _Requirements: 9.1, 9.2, 9.3, 9.4, 9.5_

  - [x] 3.2 Create `src/dependencies.py` with auth dependencies
    - `get_current_user(request)`: extract user_id and group from session, raise 401 if missing
    - `require_admin(request)`: like get_current_user but also checks group == "Admin", raise 403 if not
    - _Requirements: 9.6, 9.7_

  - [ ]* 3.3 Write property test: Unauthenticated requests are rejected (Property 3)
    - **Property 3: Unauthenticated requests to protected routes are rejected**
    - Generate route paths (excluding /login); verify redirect or 401 without session
    - **Validates: Requirements 1.5, 9.1, 9.2, 9.3**

  - [ ]* 3.4 Write property test: Admin routes require Admin group (Property 12)
    - **Property 12: Admin routes require Admin group**
    - Authenticate as Reader, request admin routes; verify 403
    - **Validates: Requirements 9.4, 9.5**

  - [ ]* 3.5 Write property test: Role-based route access (Property 13)
    - **Property 13: Role-based route access**
    - Verify Admin can access all routes; Reader can only access /chat and POST /api/chat
    - **Validates: Requirements 9.6, 9.7**

- [x] 4. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 5. Implement login router and template
  - [x] 5.1 Create `src/routers/auth.py` with login/logout routes
    - `GET /login`: render `templates/login.html`
    - `POST /login`: validate user_id via AccessControlService, set session (user_id + group), redirect to `/admin` for Admin or `/chat` for Reader
    - `POST /logout`: clear session, redirect to `/login`
    - _Requirements: 1.1, 1.3, 1.4_

  - [x] 5.2 Create `templates/login.html`
    - Extend `base.html`, show text input for user_id, submit button, and error message area
    - _Requirements: 1.1_

  - [ ]* 5.3 Write property test: Login redirects to group-appropriate page (Property 1)
    - **Property 1: Login redirects to group-appropriate landing page**
    - Generate users with Admin/Reader groups; verify redirect target matches group
    - **Validates: Requirements 1.3**

  - [ ]* 5.4 Write property test: Login with non-existent user_id is rejected (Property 2)
    - **Property 2: Login with non-existent user_id is rejected**
    - Generate user_ids not in DB; verify no session established and error returned
    - **Validates: Requirements 1.4**

- [x] 6. Implement user management endpoints and template
  - [x] 6.1 Add user management endpoints to `src/routers/admin.py`
    - `GET /admin/user-manager`: render `templates/admin/user_manager.html`
    - `GET /api/admin/users`: list all users via AccessControlService
    - `POST /api/admin/users`: create user with user_id and group_name, return 409 on duplicate, 400 on invalid group
    - `DELETE /api/admin/users/{user_id}`: delete user, return 404 if not found
    - _Requirements: 2.2, 2.3, 2.4, 2.5, 2.6, 2.7, 2.8, 2.9_

  - [x] 6.2 Create `templates/admin/user_manager.html`
    - Extend `base.html`, show user list table (user_id, group), create user form (user_id input + group select), delete button per user
    - _Requirements: 2.2, 2.3, 2.5_

- [x] 7. Implement permission management endpoints
  - [x] 7.1 Add permission API endpoints to `src/routers/admin.py`
    - `GET /api/admin/permissions/{group_name}`: return group's permitted doc_ids
    - `POST /api/admin/permissions`: grant permission (group_name + doc_id), validate group and doc exist, return 404 if not
    - `DELETE /api/admin/permissions/{group_name}/{doc_id}`: revoke permission
    - `GET /api/admin/doc-permissions/{doc_id}`: return groups with access to a doc
    - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6_

- [x] 8. Checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

- [x] 9. Integrate permission UI into KB Manager page
  - [x] 9.1 Update `templates/admin/kb_manager.html` to show permission controls
    - For each document, display current group permissions (which groups have access)
    - Add toggle/checkbox for Reader group access per document
    - Show indicator that Admin always has access (non-removable)
    - Wire toggle to POST/DELETE `/api/admin/permissions` endpoints via fetch
    - _Requirements: 6.1, 6.2, 6.3_

- [x] 10. Modify RAGService for access-controlled queries
  - [x] 10.1 Update `src/services/rag.py` to accept optional `where` filter
    - Modify `query()` to accept optional `doc_ids: list[str] | None` parameter
    - When `doc_ids` is provided, add `where={"doc_id": {"$in": doc_ids}}` to ChromaDB query
    - Modify `answer()` to accept and pass through `doc_ids` parameter
    - Modify `_retrieve_for_question()` to accept and pass through `doc_ids` parameter
    - _Requirements: 5.2, 5.4_

  - [ ]* 10.2 Write property test: Query results only contain authorized documents (Property 10)
    - **Property 10: Query results only contain authorized documents**
    - Mock ChromaDB collection, generate allowed doc_id sets, verify only authorized chunks returned
    - **Validates: Requirements 5.2, 5.4**

- [x] 11. Modify chat router for access filtering
  - [x] 11.1 Update `src/routers/chat.py` to pass allowed doc_ids
    - Import AccessControlService and get_current_user dependency
    - In `chat()` endpoint: get user's group from session, call `get_allowed_doc_ids(group)`, if empty return "no documents accessible" response, otherwise pass doc_ids to `rag.answer()`
    - _Requirements: 5.1, 5.2, 5.3_

- [x] 12. Modify IngestionService for admin auto-access
  - [x] 12.1 Update `src/services/ingestion.py` to grant Admin access on ingestion
    - After successful ingestion (status == "success"), call `AccessControlService.grant_admin_access(doc_id)`
    - Do not grant Reader group access (default-deny)
    - _Requirements: 4.1, 4.2_

  - [ ]* 12.2 Write property test: Ingestion auto-grants Admin and denies Reader (Property 9)
    - **Property 9: Ingestion auto-grants Admin and denies Reader**
    - After ingestion, verify Admin has permission and Reader does not
    - **Validates: Requirements 4.1, 4.2**

- [x] 13. Implement document deletion cascading
  - [x] 13.1 Update `src/routers/admin.py` `delete_kb_doc` endpoint to cascade permissions
    - After deleting a document via MCP, call `AccessControlService.delete_doc_permissions(doc_id)`
    - _Requirements: 8.1_

- [x] 14. Update base template and admin dashboard
  - [x] 14.1 Update `templates/base.html` for auth-aware navigation
    - Conditionally show Admin nav link only for Admin group users
    - Always show Chat link for authenticated users
    - Add Logout button/link that POSTs to `/logout`
    - Hide nav entirely on login page
    - _Requirements: 9.6, 9.7_

  - [x] 14.2 Update `templates/admin/dashboard.html` to add User Manager link
    - Add "User Manager" action button linking to `/admin/user-manager`
    - _Requirements: 2.1_

- [x] 15. Wire everything together in main.py
  - [x] 15.1 Update `src/main.py` to register middleware and initialize services
    - Add Starlette `SessionMiddleware` with `session_secret_key` from settings
    - Add `AuthEnforcementMiddleware`
    - Initialize `AccessControlService` and call `init_db()` on startup
    - Include auth router (`src/routers/auth.py`)
    - Change root `/` to redirect to `/login`
    - _Requirements: 1.2, 1.5, 7.2, 9.1_

- [x] 16. Final checkpoint - Ensure all tests pass
  - Ensure all tests pass, ask the user if questions arise.

## Notes

- Tasks marked with `*` are optional and can be skipped for faster MVP
- Each task references specific requirements for traceability
- Checkpoints ensure incremental validation
- Property tests use Hypothesis with `@settings(max_examples=100)`
- The MCP server remains unauthenticated — only the FastAPI app gets session enforcement
- All property tests should be placed in `tests/` directory (e.g., `tests/test_access_control_properties.py`)
