# Development Log

## [2026-08-30] Microservices Scaffolding: Production Service & Order Alerts Service

### 1. Overview
Scaffolded two independent Python services decoupled from the monolithic `car_plant_db` schema:
1. **`production-service/`**: Owns vehicle production workflow and assembly section tracking.
2. **`order-alerts-service/`**: Owns customer vehicle orders and quality control defect/issue alerting.

Each service was created with its own directory, Flask application skeleton, configuration module, SQLite database manager, DDL schema, initialization/seeding script, and active `/health` endpoint.

---

### 2. Scaffolded Folder Structure

```
dbms/
├── production-service/
│   ├── app.py                  # Flask skeleton with /health route
│   ├── config.py               # Environment configuration loader
│   ├── database.py             # SQLite connection helper & teardown handler
│   ├── init_db.py              # Script to build & seed production.db
│   ├── schema.sql              # DDL & seed data for production domain
│   ├── production.db           # Local SQLite database
│   ├── requirements.txt        # Python package dependencies
│   ├── .env.example            # Environment variables template
│   └── README.md               # Service run guide and documentation
│
├── order-alerts-service/
│   ├── app.py                  # Flask skeleton with /health route
│   ├── config.py               # Environment configuration loader
│   ├── database.py             # SQLite connection helper & teardown handler
│   ├── init_db.py              # Script to build & seed order_alerts.db
│   ├── schema.sql              # DDL & seed data for orders/alerts domain
│   ├── order_alerts.db         # Local SQLite database
│   ├── requirements.txt        # Python package dependencies
│   ├── .env.example            # Environment variables template
│   └── README.md               # Service run guide and documentation
│
├── carplant/                   # Existing application
├── schema.sql                  # Monolithic MySQL reference schema
└── DEV_LOG.md                  # Development log (uncommitted)
```

---

### 3. Database Ownership & Tables

#### Production Service (`production-service/`)
* **`CAR_PRODUCTION`**: Vehicle build records, starting date, and manufacturing status (`in_production`, `completed`).
* **`PRODUCTION_SECTION`**: Factory assembly stages (`Body Shop`, `Paint Shop`, `Engine Assembly`, `Trim and Chassis`, `Final Assembly`, `Quality Inspection`).
* **`SECTION_PROGRESS`**: Tracking progress and worker assignments per vehicle through each assembly section (`pending`, `completed`, `failed`).

#### Order & Alerts Service (`order-alerts-service/`)
* **`ORDER_TABLE`**: Customer orders linked to car variants, salespersons, and statuses (`pending`, `accepted`, `in_production`, `completed`, `delivered`).
* **`ISSUE_LOG`**: Quality control alerts, defect descriptions, timestamps, and resolution statuses (`open`, `resolved`).

---

### 4. Assumptions Made
1. **Decoupled Cross-Domain References**:
   * Foreign keys crossing service boundaries (such as `CAR_PRODUCTION.Order_ID` referencing orders, `ISSUE_LOG.Car_ID` referencing cars, and `Worker_ID`/`Reporter_ID`/`Customer_ID`/`Salesperson_ID` referencing user domain records) are treated as **logical reference IDs** (integers) rather than hard cross-database foreign key constraints.
2. **Local Development Isolation**:
   * Each service utilizes its own local SQLite database file (`production.db` and `order_alerts.db`) populated with seed data corresponding to the original `schema.sql` records.
3. **Framework & Driver**:
   * Flask 3.x with the Python standard library `sqlite3` driver was used to provide a lightweight, zero-boilerplate runtime consistent with the repository's existing Flask environment.
4. **Port Allocation**:
   * Default development ports were assigned as `5001` for `production-service` and `5002` for `order-alerts-service` to avoid port conflict with default web services on `5000`.

---

## [2026-08-30] Production Service CRUD & Section Advancement Implementation

### 1. Endpoints Added

#### Production Sections (`PRODUCTION_SECTION`)
* `GET /sections`: List all defined production stages ordered by `Section_ID`.
* `GET /sections/<int:section_id>`: Retrieve specific section details.
* `POST /sections`: Add a new production section with unique name constraint validation (`201 Created` / `409 Conflict`).
* `PUT /sections/<int:section_id>`: Rename an existing section.
* `DELETE /sections/<int:section_id>`: Remove a section with foreign key protection preventing deletion if referenced by progress logs.

#### Car Production (`CAR_PRODUCTION`)
* `GET /cars`: List all car production records (supports filtering by `?status=`, `?order_id=`, `?variant_id=`).
* `GET /cars/<int:car_id>`: Retrieve single car information including its detailed section progress timeline.
* `POST /cars`: Register a new car for manufacturing with optional `auto_init_sections` (defaults to `true` to auto-populate all factory stages as `pending`).
* `PUT /cars/<int:car_id>`: Update car attributes (`status`, `production_start_date`, `order_id`, `variant_id`).
* `DELETE /cars/<int:car_id>`: Delete car record with automatic SQLite cascading removal of progress entries.

#### Section Advancement (`Workflow Endpoint`)
* `POST /cars/<int:car_id>/advance-section`:
  * Advances the car to the next pending stage (or a specific `section_id`).
  * Accepts `worker_id`, `completion_date` (defaults to today), and `completion_status` (defaults to `completed`).
  * Checks remaining stages: if all sections reach `completed`, automatically transitions `CAR_PRODUCTION.Status` to `completed`.
  * Returns detailed state including the completed stage, next upcoming stage, and final vehicle status.

#### Section Progress (`SECTION_PROGRESS`)
* `GET /progress`: List progress logs (supports filtering by `?car_id=`, `?section_id=`, `?worker_id=`, `?status=`).
* `GET /progress/<int:progress_id>`: Retrieve a single progress record.
* `POST /progress`: Create a manual progress entry.
* `PUT /progress/<int:progress_id>`: Update progress record attributes.
* `DELETE /progress/<int:progress_id>`: Delete a progress entry.

---

### 2. Key Decisions
1. **Strict Parameterized Queries**:
   * Every SQL statement is executed with SQLite `?` parameter placeholders with query parameters passed as tuples. No string formatting or concatenation is used for dynamic query construction.
2. **Auto-Progress Initialization**:
   * When a car production entry is created via `POST /cars`, `SECTION_PROGRESS` rows are automatically seeded for all active sections with `pending` status.
3. **Automated Completion State Machine**:
   * Advancing the final pending stage of a car automatically sets `CAR_PRODUCTION.Status = 'completed'`, maintaining synchronized state without requiring separate manual status updates.
4. **Foreign Key Cascades Enabled**:
   * SQLite connections activate `PRAGMA foreign_keys = ON;` upon connection initialization, guaranteeing referential integrity and cascade deletes.

---

### 3. Anything Deferred
1. **Synchronous Inter-Service Calls**:
   * Validating `order_id` against `order-alerts-service` or worker IDs against an external user service was deferred until cross-service RPC/HTTP clients or API gateways are added.
2. **Event Publishing / Messaging**:
   * Emitting message events (e.g. RabbitMQ/Kafka) when a car section advances or when production completes was deferred for future asynchronous integration.
3. **Batch Stage Advancement**:
   * Advancing batches of cars through a section simultaneously in a single API call was deferred in favor of individual vehicle stage tracking.

---

## [2026-08-30] Order & Alerts Service CRUD & Inter-Service Integration

### 1. Endpoints Added

#### Customer Orders (`ORDER_TABLE`)
* `GET /orders`: List customer orders (supports filtering by `?status=`, `?customer_id=`, `?variant_id=`, `?salesperson_id=`).
* `GET /orders/<int:order_id>`: Retrieve specific order details.
* `POST /orders`: Create a new vehicle order (`customer_id`, `variant_id`, `salesperson_id`, `order_date`, `status`).
* `PUT /orders/<int:order_id>`: Update order status or attributes.
* `DELETE /orders/<int:order_id>`: Delete an order record.

#### Quality & Issue Alerts (`ISSUE_LOG`)
* `GET /issues`: List logged issues/alerts (supports filtering by `?status=`, `?car_id=`, `?reporter_id=`).
* `GET /issues/<int:issue_id>`: Retrieve specific issue with live production stage context (`?include_context=true`).
* `POST /issues`: Log a new quality issue and query the Production Service to attach the car's current assembly stage.
* `PUT /issues/<int:issue_id>`: Update issue details (automatically sets `Resolved_At` timestamp when status transitions to `resolved`).
* `DELETE /issues/<int:issue_id>`: Delete an issue record.

---

### 2. How the Inter-Service Call Works
1. **Trigger**: When a user or system creates a new quality alert via `POST /issues`, the request includes `car_id`, `reporter_id`, and `description`.
2. **HTTP Client Execution (`production_client.py`)**:
   * The client initiates an HTTP `GET` request to `${PRODUCTION_SERVICE_URL}/cars/<car_id>` with a 3.0s timeout and standardized headers.
   * `PRODUCTION_SERVICE_URL` is configurable via `.env` (defaults to `http://127.0.0.1:5001`).
3. **Active Stage Parsing**:
   * The client inspects the car's `progress` array returned by the Production Service.
   * It scans for the earliest section in sequence where `Completion_Status != 'completed'` to determine the current active assembly stage (e.g. `Trim and Chassis`, Section ID 4).
   * If all stages are completed and car status is `completed`, it notes `Production Completed / Final Inspection Passed`.
4. **Enriched Alert Response**:
   * The issue is saved in `ISSUE_LOG` (SQLite), and the response is returned with HTTP 201 containing both the persisted alert record and the live `production_context`:
     ```json
     {
       "Issue_ID": 3,
       "Car_ID": 2,
       "Reporter_ID": 4,
       "Description": "Bumper alignment off by 2mm during assembly check.",
       "Status": "open",
       "Created_At": "2026-08-30 14:18:46",
       "Resolved_At": null,
       "production_context": {
         "car_id": 2,
         "car_status": "in_production",
         "current_section_id": 4,
         "current_section_name": "Trim and Chassis",
         "service_status": "connected"
       }
     }
     ```
5. **Resilient Error & Fallback Handling**:
   * If the Production Service is offline, unreachable, or returns a 404 (car ID not yet created), the issue log is still safely created and committed, and `production_context` returns with `service_status: "disconnected"` / `"unknown"` along with diagnostic details.

---

### 3. Key Decisions
1. **Zero-Dependency Standard Library HTTP Client**:
   * Implemented the inter-service call using Python's built-in `urllib.request` inside `production_client.py`, avoiding external HTTP library baggage while providing robust timeout and exception handling.
2. **Strict SQL Parameterization**:
   * All database queries in `order-alerts-service/routes.py` strictly employ SQLite `?` parameter placeholders with parameter tuples to prevent SQL injection.
3. **Automated Timestamping on Resolution**:
   * Updating an issue to `status: "resolved"` via `PUT /issues/<id>` automatically calculates and persists the `Resolved_At` timestamp if not explicitly supplied.

---

## [2026-08-30] Production Service: Concurrent Batch Progress Updates (`POST /section-progress/batch`)

### 1. How Concurrency Was Implemented
* **Endpoint**: `POST /section-progress/batch` in `production-service/`.
* **Execution Model**: Employs Python's standard `concurrent.futures.ThreadPoolExecutor` to process a collection of progress updates asynchronously across multiple worker threads.
* **Thread-Isolated SQLite Architecture**:
  * SQLite forbids sharing connection/cursor instances across thread boundaries (`sqlite3.ProgrammingError: SQLite objects created in a thread can only be used in that same thread`).
  * In `_process_single_progress_update`, every worker thread opens its own independent SQLite connection (`sqlite3.connect(Config.DATABASE_PATH, timeout=20.0)`).
  * `PRAGMA foreign_keys = ON;` and `detect_types` are configured per thread connection.
  * Futures are submitted to the executor, and results are resolved sequentially to preserve the original order of the incoming update list.

---

### 2. Thread Pool Size Chosen & Rationale
* **Configured Size**: `max_workers = min(max(1, len(items)), 8)`
* **Rationale**:
  1. **SQLite Concurrency Realities**: SQLite is a file-based embedded database that utilizes file-level locking for write operations (only one writer transaction can commit at a time). Over-allocating worker threads (e.g. 30–50+ threads) causes heavy write lock contention and `database is locked` operational timeouts.
  2. **I/O & Validation Efficiency**: A thread pool bounded between 1 and 8 workers delivers concurrency for JSON validation, parameterized query preparation, stage progression checking, and connection dispatching while keeping SQLite lock contention minimal.

---

### 3. Failure Handling Approach
1. **Isolated Per-Item Transactions**:
   * Each batch item runs inside its own isolated `try...except...finally` block with independent `conn.commit()` and `conn.rollback()`.
2. **Partial Failure Resilience**:
   * If an update fails (e.g. invalid `Progress_ID`, malformed JSON, or invalid status string), only that single item is marked with `"status": "error"`, while all valid updates in the same payload commit successfully.
3. **Multi-Status HTTP Response Reporting**:
   * If all items succeed: returns `HTTP 200 OK`.
   * If some items succeed and some fail: returns `HTTP 207 Multi-Status`.
   * If all items fail: returns `HTTP 400 Bad Request`.
   * Response structure provides aggregate counts (`total_received`, `successful_count`, `failed_count`) alongside itemized results containing either the updated record data or the specific error explanation.

---

## [2026-08-30] JWT-Based Authentication & Role-Based Access Control (RBAC)

### 1. Authentication Approach
* **Standard HS256 JWT Tokens**:
  * Implemented self-contained, standard RFC 7519 JSON Web Token authentication using Python standard library cryptographic primitives (`hmac`, `hashlib`, `base64`, `json`, `time`) with zero external dependency overhead in `auth.py`.
  * Claims included in token payload: `user_id`, `email`, `role`, `name`, `iat` (issued at), and `exp` (expiration timestamp).
* **Login Endpoint (`POST /login`)**:
  * Available in both services for standalone or unified testing.
  * Accepts email or role identifier (`alice.manager@carplant.com`, `david.worker@carplant.com`, `bob.sales@autoprime.com`, etc.) and issues a signed Bearer token.
* **Route Protection Decorators**:
  * `@jwt_required`: Inspects `Authorization: Bearer <token>`, validates signature and expiration, and populates `g.current_user`. Returns `401 Unauthorized` on missing/invalid tokens.
  * `@roles_required(*allowed_roles)`: Validates `g.current_user["role"]` against the endpoint's permitted roles. Returns `403 Forbidden` if unauthorized.

---

### 2. Role Restrictions Applied Per Endpoint

#### Production Service (`production-service/`)
| Endpoint | Method | Allowed Roles | Description / Enforcement |
|---|---|---|---|
| `/login` | `POST` | *Public* | Issues test JWT token |
| `/health` | `GET` | *Public* | Liveness / health probe |
| `/sections` | `GET` | `manager`, `factory_worker`, `salesperson` | Read-only access to assembly sections |
| `/sections` | `POST`, `PUT`, `DELETE` | `manager` | Structural section management |
| `/cars` | `GET`, `GET /<id>` | `manager`, `factory_worker`, `salesperson` | View car manufacturing status |
| `/cars` | `POST`, `PUT`, `DELETE` | `manager`, `factory_worker` | Create and modify car builds |
| `/cars/<id>/advance-section` | `POST` | `manager`, `factory_worker` | Progress car assembly stages (`salesperson` receives 403) |
| `/progress` | `GET`, `GET /<id>` | `manager`, `factory_worker`, `salesperson` | View section progress timeline |
| `/progress` | `POST`, `PUT`, `DELETE` | `manager`, `factory_worker` | Modify individual progress records |
| `/section-progress/batch` | `POST` | `manager`, `factory_worker` | Concurrent batch stage updates (`salesperson` receives 403) |

#### Order & Alerts Service (`order-alerts-service/`)
| Endpoint | Method | Allowed Roles | Description / Enforcement |
|---|---|---|---|
| `/login` | `POST` | *Public* | Issues test JWT token |
| `/health` | `GET` | *Public* | Liveness / health probe |
| `/orders` | `POST` | **`manager`, `salesperson`** | **Create customer orders (`factory_worker` receives 403)** |
| `/orders/<id>` | `PUT`, `DELETE` | `manager`, `salesperson` | Update or cancel customer orders |
| `/orders` | `GET`, `GET /<id>` | `manager`, `salesperson`, `factory_worker` | View customer order records |
| `/issues` | `GET`, `GET /<id>` | `manager`, `salesperson`, `factory_worker` | View logged quality defects |
| `/issues` | `POST`, `PUT`, `DELETE` | `manager`, `salesperson`, `factory_worker` | Report and resolve quality defects |

---

### 3. Secrets & Configuration Needed
* **`JWT_SECRET_KEY`**:
  * Environment variable used for HMAC-SHA256 signature signing and verification.
  * Configurable in `.env` (defaults to `"car-plant-super-secret-jwt-key-2026"` for local dev).
* **`JWT_EXPIRATION_HOURS`**:
  * Token time-to-live setting (defaults to `24` hours).
* **Sample Test Accounts (from `schema.sql`)**:
  * Manager: `alice.manager@carplant.com` (`user_id: 1`)
  * Salespersons: `bob.sales@autoprime.com` (`user_id: 2`), `carol.sales@drivezone.com` (`user_id: 3`)
  * Factory Workers: `david.worker@carplant.com` (`user_id: 4`), `eva.worker@carplant.com` (`user_id: 5`), `frank.worker@carplant.com` (`user_id: 6`)

---

## [2026-08-30] Database Query Audit & Input Validation

### 1. What Was Audited
* **Scope**: Complete audit of all database interactions and SQL queries across `production-service/` and `order-alerts-service/` (including all route handlers, database initialization scripts, background thread workers, and helper clients).
* **Audit Methodology**:
  - Full codebase grep and AST inspection for `cursor.execute`, `cursor.executescript`, raw f-strings, `%` formatting, and string concatenation with user variables.
  - Verification of query binding syntax across all `SELECT`, `INSERT`, `UPDATE`, and `DELETE` operations.

---

### 2. Audit Findings & Fixes
* **100% Parameterized Query Compliance**:
  - Confirmed that every database statement receiving user input utilizes SQLite `?` parameter placeholders with arguments passed as tuples.
  - Zero instances of dynamic f-string formatting, string interpolation, or unsanitized string concatenation were found in SQL execution paths.
* **Safe Dynamic Filter Construction**:
  - Filter queries (`GET /cars`, `GET /progress`, `GET /orders`, `GET /issues`) append only static SQL clauses (e.g. ` AND Status = ?`) while binding validated query arguments strictly through parameter tuples.
* **Query Parameter Type Sanitization**:
  - Added strict type checking and integer casting for all query string parameters before passing them to the parameter tuple.

---

### 3. Validation Rules Added ([`validators.py`](file:///e:/project/car%20management/dbms/production-service/validators.py) & [`validators.py`](file:///e:/project/car%20management/dbms/order-alerts-service/validators.py))

1. **Integer & Identifier Constraints**:
   - `validate_positive_int`: Validates positive integer values (`id > 0`). Rejects negative numbers, zero (unless `allow_zero=True` is explicitly specified for worker placeholders), and non-integer types with descriptive `400 Bad Request` messages.
2. **String & Length Constraints**:
   - `validate_string`: Trims whitespace, rejects blank/whitespace-only strings, and enforces database schema-aligned length limits:
     - Section names: 1 to 150 characters (matches `VARCHAR(150)`).
     - Issue descriptions: 1 to 2000 characters.
     - User identifiers: 1 to 255 characters.
3. **Enumerated Status Constraints**:
   - `validate_status`: Enforces strict membership against allowed status sets:
     - Car statuses: `('in_production', 'completed')`.
     - Progress statuses: `('pending', 'completed', 'failed')`.
     - Order statuses: `('pending', 'accepted', 'in_production', 'completed', 'delivered')`.
     - Issue statuses: `('open', 'resolved')`.
4. **Date & Timestamp Formatting**:
   - `validate_iso_date`: Strictly parses ISO date strings (`YYYY-MM-DD`) via `datetime.date.fromisoformat`.
   - `validate_iso_datetime`: Validates full timestamp strings (`YYYY-MM-DD HH:MM:SS` or ISO 8601).
5. **Boolean Parameter Parsing**:
   - `validate_boolean`: Safely parses boolean values (e.g. `auto_init_sections`) from JSON booleans or string flags (`true`/`false`).

---

## [2026-08-30] Automated Pytest Test Suite

### 1. What's Covered

#### Production Service (`production-service/tests/test_production_service.py` — 8 tests)
1. **Single Section Progress Update & Stage Advancement**:
   - `test_single_section_progress_update`: Direct progress update via `PUT /progress/<id>` and automated sequential stage progression via `POST /cars/<id>/advance-section`.
2. **Concurrent Batch Updates & Partial Failure Handling**:
   - `test_concurrent_batch_section_progress_update`: Concurrently updates multiple progress records via `POST /section-progress/batch` using `ThreadPoolExecutor` and thread-safe SQLite connections.
   - `test_batch_partial_failure_handling`: Verifies that invalid batch items return `HTTP 207 Multi-Status` without aborting valid operations in the same batch.
3. **Authentication & Role Authorization Rejection**:
   - `test_auth_rejection_missing_token`: Validates `HTTP 401 Unauthorized` on requests missing the `Authorization: Bearer <token>` header.
   - `test_auth_rejection_invalid_token`: Validates `HTTP 401 Unauthorized` on malformed tokens and forged HMAC signatures.
   - `test_role_authorization_forbidden_for_salesperson`: Validates `HTTP 403 Forbidden` when Salesperson attempts production updates or section progression.
4. **SQL Injection Attack Neutralization**:
   - `test_sql_injection_in_query_params_rejected`: Validates rejection of SQL injection payloads in query filters (`?status=' OR '1'='1` and `?order_id=1; DROP TABLE...`).
   - `test_sql_injection_in_json_payload_neutralized`: Validates that SQL injection in JSON strings (`{"section_name": "Body'; DROP TABLE PRODUCTION_SECTION;--"}`) is safely parameterized, stored as literal string text, and never executed as SQL.

#### Order & Alerts Service (`order-alerts-service/tests/test_order_alerts_service.py` — 7 tests)
1. **Issue Log Creation & Inter-Service Production Alerts**:
   - `test_issue_creation_triggers_production_alert`: Validates that `POST /issues` queries the Production Service (`GET /cars/2`) and enriches the response payload with `production_context` (active section name: `Trim and Chassis`, `service_status: "connected"`).
   - `test_issue_creation_offline_fallback`: Validates that issue logging succeeds with graceful fallback (`service_status: "disconnected"`) when Production Service is offline.
2. **Authentication & Order Role Restrictions**:
   - `test_auth_rejection_missing_token`: Validates `HTTP 401 Unauthorized` when token is missing.
   - `test_auth_rejection_invalid_token`: Validates `HTTP 401 Unauthorized` when token is corrupted.
   - `test_order_creation_role_restrictions`: Validates that Salesperson can create orders (`HTTP 201 Created`) while Factory Worker is rejected (`HTTP 403 Forbidden`).
3. **SQL Injection Attack Neutralization**:
   - `test_sql_injection_in_query_params_rejected`: Validates rejection of `UNION SELECT` and Boolean tautology injections in URL query parameters.
   - `test_sql_injection_in_json_payload_neutralized`: Validates that SQL injection attempts in issue descriptions (`"Defect'; DELETE FROM ORDER_TABLE;--"`) are stored as literal string data without compromising other tables.

---

### 2. Test Count
* **Production Service Tests**: 8 passed
* **Order & Alerts Service Tests**: 7 passed
* **Total Pytest Count**: **15 passed (100% pass rate)**

---

### 3. How to Run Tests

#### Unified Test Runner (Runs all service suites):
```bash
python run_tests.py
```

#### Individual Service Test Runners:
```bash
# Production Service
cd production-service
python -m pytest tests/ -v

# Order & Alerts Service
cd order-alerts-service
python -m pytest tests/ -v
```

---

## [2026-08-30] Containerization & Full Build Interview Recap

### 1. Docker Setup Architecture
* **Service Dockerfiles** ([`production-service/Dockerfile`](file:///e:/project/car%20management/dbms/production-service/Dockerfile) & [`order-alerts-service/Dockerfile`](file:///e:/project/car%20management/dbms/order-alerts-service/Dockerfile)):
  - Built on `python:3.12-slim` for minimal image footprint.
  - Configures `PYTHONDONTWRITEBYTECODE=1` and `PYTHONUNBUFFERED=1` for optimal container logging.
  - Automatically initializes SQLite tables and seeds upon container bootstrap (`python init_db.py && python app.py`).
  - Exposes port `5001` (Production Service) and port `5002` (Order & Alerts Service).
* **Multi-Container Orchestration** ([`docker-compose.yml`](file:///e:/project/car%20management/dbms/docker-compose.yml)):
  - **Bridge Network (`carplant-network`)**: Enables DNS resolution allowing `order-alerts-service` to call `http://production-service:5001`.
  - **Startup Sequencing & Healthchecks**: Configures HTTP healthcheck probes (`/health`) with `depends_on: { production-service: { condition: service_healthy } }` ensuring Production Service is ready before Order & Alerts starts.
  - **Environment Injection**: Centralizes port bindings, JWT secrets, and inter-service URLs.

---

### 2. One-Paragraph Build Recap (For Technical Interviews)

> "In this project, I decoupled a monolithic car manufacturing relational schema into two high-cohesion, low-coupling microservices: a **Production Service** managing shop-floor assembly stage progression and vehicle lifecycle state machines, and an **Order & Alerts Service** managing commercial orders and defect triage. I implemented synchronous inter-service communication where defect alerts dynamically enrich incident reports with live vehicle assembly context from the Production Service while maintaining graceful offline fallbacks. To handle high-volume shop-floor telemetry, I designed a multi-threaded batch update endpoint using Python’s `ThreadPoolExecutor` with thread-isolated SQLite connections and `HTTP 207 Multi-Status` partial failure resiliency. I secured both services using RFC 7519 standard HS256 JWT role-based access control (Manager, Salesperson, Factory Worker), audited and ensured 100% SQL query parameterization to eliminate injection vectors, built a comprehensive input validation layer, containerized the full architecture with Docker Compose and healthchecks, and validated system integrity with an automated 15-test `pytest` suite achieving a 100% pass rate."







