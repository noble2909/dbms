# Order & Alerts Service

Microservice responsible for managing customer orders and quality control defect alerts, with live integration to the Production Service and JWT role-based security.

## Tables Owned
* `ORDER_TABLE`: Records of customer purchase orders.
* `ISSUE_LOG`: Quality control alerts and defect tracking logs.

## Getting Started

### 1. Install Dependencies
```bash
pip install -r requirements.txt
```

### 2. Initialize the Database
```bash
python init_db.py
```
This generates `order_alerts.db` and loads seed orders and issue records.

### 3. Run the Service
```bash
python app.py
```
The service will start on port `5002`.

---

## Authentication & Role-Based Access Control

### 1. Obtain a JWT Token (`POST /login`)
```bash
curl -X POST http://127.0.0.1:5002/login \
  -H "Content-Type: application/json" \
  -d '{"email": "bob.sales@autoprime.com"}'
```
Test accounts available:
* `alice.manager@carplant.com` (Role: `manager`)
* `bob.sales@autoprime.com` (Role: `salesperson`)
* `david.worker@carplant.com` (Role: `factory_worker`)

### 2. Role Permissions Matrix
| Action | Endpoint | Allowed Roles |
|---|---|---|
| **Health Check** | `GET /health` | Public |
| **Login** | `POST /login` | Public |
| **Create Customer Order** | `POST /orders` | **`manager`, `salesperson`** (*`factory_worker` receives 403*) |
| **Manage Orders** | `PUT /orders/<id>`, `DELETE /orders/<id>` | `manager`, `salesperson` |
| **View Orders / Issues** | `GET /orders`, `GET /issues` | `manager`, `salesperson`, `factory_worker` |
| **Report / Update Quality Alert** | `POST /issues`, `PUT /issues/<id>` | `manager`, `salesperson`, `factory_worker` |

---

## API Endpoints (Include `Authorization: Bearer <token>`)

### Create Order (Salesperson / Manager)
```bash
curl -X POST http://127.0.0.1:5002/orders \
  -H "Authorization: Bearer <SALESPERSON_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"customer_id": 1, "variant_id": 2, "salesperson_id": 2, "status": "pending"}'
```

### Create Quality Issue with Inter-Service Production Lookup
```bash
curl -X POST http://127.0.0.1:5002/issues \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"car_id": 2, "description": "Suspension mounting fastener loose"}'
```
* Queries `production-service` (`GET /cars/2`) to attach the car's current assembly stage (`Trim and Chassis`).
