# Requirements Document

## Introduction

This feature adds group-based document access control to the existing RAG application. Currently, all ingested documents are queryable by every visitor with no restrictions. The goal is to introduce a simple user login (user_id lookup, no password), group-based permissions (Admin and Reader), and retrieval-time filtering so that when a user queries the system, only documents their group has been granted access to are included in the vector search results and LLM context. Restricted content must never reach the user, even partially through citations or context snippets. All access control data (users, groups, group-document permissions) is stored in a single SQLite database file. Admin users automatically receive access to every newly ingested document, while Reader users get no access by default (default-deny).

The Login_Page is the mandatory entry point for the entire application. Every route and API endpoint is protected by session authentication, with the sole exceptions being the Login_Page itself and the login POST endpoint. Users in the Admin_Group see the admin dashboard, KB manager, user manager, and chat pages. Users in the Reader_Group see only the chat page. A dedicated User_Manager_Page at /admin/user-manager allows admins to create users with group assignment, list all users, and delete users.

## Glossary

- **Access_Control_Service**: The service responsible for managing users, groups, and group-level document permissions in the SQLite database.
- **Login_Page**: The mandatory entry point of the application, served at /login. A simple web page that prompts for a user_id. If the user_id exists in the database, the session is established with the user's group membership. No password is required. The Login_Page and its POST endpoint are the only publicly accessible routes in the entire application.
- **Session_Middleware**: The FastAPI middleware or dependency that checks whether the current request has an authenticated session (set via the Login_Page) and resolves the user_id and group membership. Enforced on every route and API endpoint except the Login_Page (GET /login) and the login submission endpoint (POST /login).
- **User_Manager_Page**: An admin page at /admin/user-manager where Admin_Group users can create new users with group assignment (Admin or Reader), view all registered users, and delete users. Linked from the Admin Dashboard.
- **User**: An identified person in the system, represented by a unique user_id and a membership in exactly one Group.
- **Group**: A named role that determines a set of capabilities. The system has two built-in groups: Admin and Reader.
- **Admin_Group**: The group whose members can ingest and manage documents, manage users, and manage group-document permissions. Members of the Admin_Group automatically receive access to all documents.
- **Reader_Group**: The group whose members can only query and chat with documents that their group has been explicitly granted access to.
- **Group_Permission**: A mapping that grants a specific Group read access to a specific Document.
- **Document**: A file (PDF or CSV) that has been ingested into the knowledge base, identified by its doc_id.
- **Allowed_Document_List**: The set of doc_ids that a user's Group has been granted permission to query against.
- **Chat_Endpoint**: The POST /api/chat route that accepts a question and returns an answer with citations.
- **RAG_Service**: The service that performs vector similarity search, retrieves chunks, builds context, and calls the LLM.
- **KB_Manager_Page**: The existing admin page at /admin/kb-manager where documents are listed and managed. Permission management UI is integrated into this page.
- **SQLite_Database**: A single SQLite file at data/access_control.db that stores all users, groups, and group-document permission records.

## Requirements

### Requirement 1: Login as Mandatory Entry Point

**User Story:** As a user, I want the login page to be the only publicly accessible page, so that no one can access any part of the application without identifying themselves first.

#### Acceptance Criteria

1. THE Login_Page SHALL be served at the /login route and present a text input field for user_id and a submit button.
2. WHEN a user navigates to the root path (/), THE application SHALL redirect the request to the Login_Page.
3. WHEN a user submits a user_id that exists in the SQLite_Database, THE Login_Page SHALL establish a session containing the user_id and group membership, and redirect the user to the appropriate landing page (admin dashboard for Admin_Group, chat page for Reader_Group).
4. WHEN a user submits a user_id that does not exist in the SQLite_Database, THE Login_Page SHALL display an error message stating the user_id was not found.
5. THE Login_Page and the login POST endpoint (POST /login) SHALL be the only routes accessible without a valid session.

### Requirement 2: User Management Page and API

**User Story:** As an admin, I want a dedicated User Manager page accessible from the admin dashboard, so that I can create users with group assignment, view all users, and delete users in one place.

#### Acceptance Criteria

1. THE Admin Dashboard SHALL display a link to the User_Manager_Page at /admin/user-manager.
2. THE User_Manager_Page SHALL display a list of all registered users showing each user's user_id and group name.
3. THE User_Manager_Page SHALL provide a form to create a new user by entering a user_id and selecting a group (Admin or Reader).
4. WHEN an admin submits the create user form, THE User_Manager_Page SHALL send a POST request to the user management API endpoint, and THE Access_Control_Service SHALL create a new user record in the SQLite_Database with the specified user_id and group membership.
5. THE User_Manager_Page SHALL provide a delete action for each listed user.
6. WHEN an admin clicks the delete action for a user, THE User_Manager_Page SHALL send a DELETE request to the user management API endpoint, and THE Access_Control_Service SHALL remove the user record from the SQLite_Database.
7. WHEN an admin sends a GET request to the user listing API endpoint, THE Access_Control_Service SHALL return all registered users with their user_id and group name.
8. IF a user creation request provides a user_id that already exists, THEN THE Access_Control_Service SHALL return an HTTP 409 response indicating the user_id is taken.
9. IF a user creation request provides a group name that is not Admin or Reader, THEN THE Access_Control_Service SHALL return an HTTP 400 response indicating an invalid group name.

### Requirement 3: Group-Level Document Permission Assignment

**User Story:** As an admin, I want to grant or revoke a group's access to specific documents from the KB Manager page, so that I can control which documents each group can query.

#### Acceptance Criteria

1. WHEN an admin sends a POST request to the permission endpoint with a group name and a doc_id, THE Access_Control_Service SHALL create a Group_Permission granting that group read access to that document in the SQLite_Database.
2. WHEN an admin sends a DELETE request to the permission endpoint with a group name and a doc_id, THE Access_Control_Service SHALL remove the Group_Permission for that group on that document from the SQLite_Database.
3. WHEN an admin sends a GET request for a specific group's permissions, THE Access_Control_Service SHALL return the list of doc_ids that group is allowed to access.
4. IF a permission grant request references a group name that does not exist, THEN THE Access_Control_Service SHALL return an HTTP 404 response.
5. IF a permission grant request references a doc_id that does not exist in the knowledge base, THEN THE Access_Control_Service SHALL return an HTTP 404 response.
6. IF a Group_Permission already exists for the given group and doc_id pair, THEN THE Access_Control_Service SHALL return the existing permission without creating a duplicate.

### Requirement 4: Admin Auto-Access on Document Ingestion

**User Story:** As an admin, I want every newly ingested document to be automatically accessible to Admin_Group users, so that admins can always query all documents without manual permission grants.

#### Acceptance Criteria

1. WHEN a new document is successfully ingested into the knowledge base, THE Access_Control_Service SHALL automatically create a Group_Permission granting the Admin_Group read access to that document.
2. THE Access_Control_Service SHALL assign no Group_Permission for the Reader_Group to a newly ingested document (default-deny for readers).

### Requirement 5: Retrieval-Time Access Filtering

**User Story:** As a user, I want the system to only return answers from documents my group is allowed to access, so that I never see content from restricted documents.

#### Acceptance Criteria

1. WHEN a user sends a question to the Chat_Endpoint, THE RAG_Service SHALL retrieve the Allowed_Document_List for the authenticated user's group before performing the vector search.
2. WHEN performing the vector similarity search, THE RAG_Service SHALL pass a ChromaDB `where` filter restricting results to chunks whose doc_id is in the user's Allowed_Document_List.
3. WHILE a user's group has no permissions assigned, THE Chat_Endpoint SHALL return a response indicating no documents are accessible, without performing a vector search.
4. THE RAG_Service SHALL exclude all chunks from unauthorized documents from the LLM context, citations, and context_used fields in the response.

### Requirement 6: Permission Management in KB Manager Page

**User Story:** As an admin, I want to manage document permissions directly from the KB Manager page, so that I can see documents and their group access in one place without navigating to a separate page.

#### Acceptance Criteria

1. THE KB_Manager_Page SHALL display each document's current group permissions alongside the document listing.
2. WHEN an admin clicks a permission control for a document, THE KB_Manager_Page SHALL allow the admin to grant or revoke access for the Reader_Group on that document.
3. THE KB_Manager_Page SHALL indicate that Admin_Group always has access to all documents and does not allow revoking Admin_Group access.

### Requirement 7: SQLite Data Persistence

**User Story:** As an admin, I want all access control data to persist in a SQLite database, so that user, group, and permission data is reliable and survives server restarts.

#### Acceptance Criteria

1. THE Access_Control_Service SHALL store all user records, group definitions, and group-document permissions in a single SQLite database file at data/access_control.db.
2. WHEN the application starts, THE Access_Control_Service SHALL initialize the SQLite_Database schema (create tables if they do not exist) and ensure the Admin and Reader groups exist.
3. WHEN a user record or Group_Permission is created or deleted, THE Access_Control_Service SHALL commit the change to the SQLite_Database before returning the response.

### Requirement 8: Document Deletion Cascading

**User Story:** As an admin, I want permissions for a document to be automatically removed when the document is deleted, so that stale permission entries do not accumulate.

#### Acceptance Criteria

1. WHEN a document is deleted from the knowledge base, THE Access_Control_Service SHALL remove all Group_Permission entries referencing that document's doc_id from the SQLite_Database.

### Requirement 9: Strict Session Enforcement and Route Protection

**User Story:** As a system owner, I want every route and API endpoint to require a valid session, so that no unauthenticated user can access any part of the application, and admin-only pages are restricted to Admin_Group users.

#### Acceptance Criteria

1. THE Session_Middleware SHALL intercept every incoming request and check for a valid session, except requests to GET /login and POST /login.
2. WHEN an unauthenticated request targets any route other than GET /login or POST /login, THE Session_Middleware SHALL redirect the request to the Login_Page.
3. WHEN an unauthenticated request targets any API endpoint other than POST /login, THE Session_Middleware SHALL return an HTTP 401 response.
4. WHEN a request targets an admin route (paths starting with /admin or /api/admin), THE Session_Middleware SHALL verify the authenticated user belongs to the Admin_Group.
5. IF a user in the Reader_Group attempts to access an admin route, THEN THE Session_Middleware SHALL return an HTTP 403 response indicating insufficient privileges.
6. WHILE a user is authenticated and belongs to the Admin_Group, THE application SHALL allow access to admin pages (/admin, /admin/kb-manager, /admin/url-picker, /admin/user-manager), the chat page (/chat), and all API endpoints.
7. WHILE a user is authenticated and belongs to the Reader_Group, THE application SHALL allow access to the chat page (/chat) and the POST /api/chat endpoint only.
