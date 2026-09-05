# Car Plant Distributed Microservices Architecture

A distributed microservices architecture refactored from a monolithic car manufacturing database schema (`car_plant_db`), featuring decoupled domain boundaries, inter-service HTTP integration, concurrent batch processing, JWT role-based access control, and full automated test coverage.

---

## Architecture Overview

```
                                  +-----------------------+
                                  |     Client / User     |
                                  +-----------+-----------+
                                              |
                   +--------------------------+--------------------------+
                   | (Port 5001)                                         | (Port 5002)
                   v                                                     v
      +-------------------------+                           +-------------------------+
      |   Production Service    |                           |  Order & Alerts Service |
      +-------------------------+                           +-------------------------+
      | * CAR_PRODUCTION        | <--- Inter-Service HTTP - | * ORDER_TABLE           |
      | * PRODUCTION_SECTION    |      (/cars/<id> context) | * ISSUE_LOG             |
      | * SECTION_PROGRESS      |                           |                         |
      +------------+------------+                           +------------+------------+
                   |                                                     |
                   v                                                     v
          [ production.db ]                                     [ order_alerts.db ]
```

### Why Split Into These Two Services?

1. **Domain-Driven Boundary Separation**:
   - **Production Service**: Manages physical factory-floor operations, assembly station sequencing (`Body Shop` -> `Paint Shop` -> `Engine Assembly` -> `Trim and Chassis` -> `Final Assembly` -> `Quality Inspection`), and manufacturing progress.
   - **Order & Alerts Service**: Manages commercial customer transactions and quality assurance defect triage.
2. **Independent Scaling & Workload Characteristics**:
   - Factory floor terminals and automated section progress updates generate frequent, high-concurrency read/write bursts during assembly shifts.
   - Customer orders and QA defect reports follow distinct commercial and incident-driven request lifecycles. Decoupling allows either service to scale independently based on demand.
3. **Fault Isolation & High Availability**:
   - If the Order & Alerts Service encounters downtime or heavy reporting loads, assembly lines continue manufacturing and updating production stages without interruption.
   - When reporting defects, the Order & Alerts Service queries the Production Service for real-time assembly context, but incorporates a graceful offline fallback if the Production Service is temporarily unreachable.
4. **Decoupled Datastores**:
   - Each service encapsulates its own isolated SQLite database file (`production.db` and `order_alerts.db`), preventing cross-domain schema dependencies, lock contention, and monolithic database bottlenecks.

---

## Batch Section Updates: Concurrency & Thread Pool Design

The `POST /section-progress/batch` endpoint processes multiple vehicle progress updates concurrently using Python's `concurrent.futures.ThreadPoolExecutor`.

### Why a Thread Pool?
* **I/O-Bound Workload**: SQLite database operations (record verification, parameterized updates, status calculations) spend significant time waiting on disk I/O. Multithreading enables concurrent execution by releasing Python's GIL during database I/O.
* **Thread-Isolated SQLite Architecture**: SQLite connections in Python are thread-affine and cannot be shared across threads. Each thread pool worker establishes its own dedicated database connection (`sqlite3.connect(timeout=20.0)`), eliminating concurrency conflicts and connection pool exhaustion.
* **Controlled Concurrency**: Worker thread allocation is dynamically capped at `min(max(1, len(items)), 8)` to maximize parallel throughput without exhausting system threads or disk queues.
* **Partial Failure Resiliency (`HTTP 207 Multi-Status`)**: Each batch item executes within an independent transaction block (`try/except/finally`). If an individual update fails (e.g. invalid status or non-existent ID), it does not roll back or abort other valid operations in the batch.

---

## Authentication & Role-Based Access Control (RBAC)

Both services implement RFC 7519 standard HS256 JWT authentication matching existing database user roles:

| Role | Test User Email | Production Service Permissions | Order & Alerts Service Permissions |
|---|---|---|---|
| **Manager** | `alice.manager@carplant.com` | Full access: CRUD sections, cars, progress, advance section, batch | Full access: CRUD orders, report and resolve issues |
| **Factory Worker** | `david.worker@carplant.com` | Create/update cars, advance section, batch progress updates | Read orders/issues, report quality defects (*Cannot create orders: `403`*) |
| **Salesperson** | `bob.sales@autoprime.com` | Read-only access (*Cannot update production: `403`*) | Create and manage customer orders, report defects |

---

## How to Run Everything Locally

### Option 1: Docker Compose (Recommended)

Run both services with containerized networking and healthchecks:

```bash
docker compose up --build
```

* **Production Service**: `http://localhost:5001`
* **Order & Alerts Service**: `http://localhost:5002`

To stop:
```bash
docker compose down
```

---

### Option 2: Native Python

#### 1. Setup Virtual Environment
```bash
python -m venv .venv
source .venv/bin/activate    # Linux/macOS
.venv\Scripts\activate       # Windows
```

#### 2. Start Production Service (Terminal 1)
```bash
cd production-service
pip install -r requirements.txt
python init_db.py
python app.py
```
*Runs on `http://127.0.0.1:5001`*

#### 3. Start Order & Alerts Service (Terminal 2)
```bash
cd order-alerts-service
pip install -r requirements.txt
python init_db.py
python app.py
```
*Runs on `http://127.0.0.1:5002`*

---

## Testing & Verification

Both services feature comprehensive `pytest` test suites covering progress state machines, concurrent batch updates, inter-service alerts, JWT authentication, role restrictions, input validation, and SQL injection neutralization.

### Run All Test Suites with Unified Runner:
```bash
python run_tests.py
```

### Run Tests Per Service:
```bash
# Production Service Tests (8 tests)
cd production-service
python -m pytest tests/ -v

# Order & Alerts Service Tests (7 tests)
cd order-alerts-service
python -m pytest tests/ -v
```

---

## Quick API Demonstration (cURL)

### 1. Login to Obtain JWT Token
```bash
# Login as Factory Worker
curl -X POST http://127.0.0.1:5001/login \
  -H "Content-Type: application/json" \
  -d '{"email": "david.worker@carplant.com"}'
```

### 2. Advance Vehicle Production Stage
```bash
curl -X POST http://127.0.0.1:5001/cars/2/advance-section \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"worker_id": 4, "completion_status": "completed"}'
```

### 3. Report Quality Issue (Enriched with Current Assembly Stage)
```bash
curl -X POST http://127.0.0.1:5002/issues \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"car_id": 2, "description": "Door seal alignment tolerance exceeded"}'
```
*The Order & Alerts Service queries the Production Service and enriches the response with `Trim and Chassis`.*