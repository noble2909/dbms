# Production Service

Microservice responsible for managing vehicle production stages and tracking with JWT role-based security.

## Tables Owned
* `CAR_PRODUCTION`: High-level production status of each ordered car.
* `PRODUCTION_SECTION`: Manufacturing assembly stages (`Body Shop`, `Paint Shop`, `Engine Assembly`, etc.).
* `SECTION_PROGRESS`: Step-by-step progress of each vehicle through assembly sections.

## Getting Started

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Initialize the Database
```bash
python init_db.py
```
This generates `production.db` and loads the initial production sections and seed records.

### 3. Run the Service
```bash
python app.py
```
The service will start on port `5001`.

---

## Authentication & Role-Based Access Control

### 1. Obtain a JWT Token (`POST /login`)
```bash
curl -X POST http://127.0.0.1:5001/login \
  -H "Content-Type: application/json" \
  -d '{"email": "david.worker@carplant.com"}'
```
Test accounts available:
* `alice.manager@carplant.com` (Role: `manager`)
* `david.worker@carplant.com` (Role: `factory_worker`)
* `bob.sales@autoprime.com` (Role: `salesperson`)

### 2. Role Permissions Matrix
| Action | Endpoint | Allowed Roles |
|---|---|---|
| **Health Check** | `GET /health` | Public |
| **Login** | `POST /login` | Public |
| **View Catalog/Cars/Progress** | `GET /sections`, `GET /cars`, `GET /progress` | `manager`, `factory_worker`, `salesperson` |
| **Advance Production Stage** | `POST /cars/<id>/advance-section` | `manager`, `factory_worker` |
| **Manage Progress Entries** | `POST /progress`, `PUT /progress/<id>` | `manager`, `factory_worker` |
| **Concurrent Batch Updates** | `POST /section-progress/batch` | `manager`, `factory_worker` |
| **Manage Factory Sections** | `POST /sections`, `PUT /sections/<id>`, `DELETE /sections/<id>` | `manager` |

---

## API Endpoints (Include `Authorization: Bearer <token>`)

### Advance Section Workflow
```bash
curl -X POST http://127.0.0.1:5001/cars/2/advance-section \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"worker_id": 4, "completion_status": "completed"}'
```

### Concurrent Batch Updates
```bash
curl -X POST http://127.0.0.1:5001/section-progress/batch \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"updates": [{"progress_id": 10, "completion_status": "completed"}, {"progress_id": 11, "completion_status": "completed"}]}'
```
