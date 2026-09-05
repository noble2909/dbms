import os
import sys
import json
import urllib.error
import unittest.mock as mock
import pytest

# Ensure order-alerts-service root is in Python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app import app
from init_db import init_db
from database import get_db

@pytest.fixture(autouse=True)
def setup_database():
    """Re-initialize SQLite database before each test."""
    init_db()

@pytest.fixture
def client():
    """Create Flask test client."""
    app.config["TESTING"] = True
    with app.test_client() as client:
        yield client

@pytest.fixture
def manager_headers(client):
    """Obtain JWT Bearer headers for Manager (Alice)."""
    res = client.post("/login", json={"email": "alice.manager@carplant.com"})
    token = res.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture
def worker_headers(client):
    """Obtain JWT Bearer headers for Factory Worker (David)."""
    res = client.post("/login", json={"email": "david.worker@carplant.com"})
    token = res.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}

@pytest.fixture
def sales_headers(client):
    """Obtain JWT Bearer headers for Salesperson (Bob)."""
    res = client.post("/login", json={"email": "bob.sales@autoprime.com"})
    token = res.get_json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ============================================================
# 1. ISSUE LOG & INTER-SERVICE PRODUCTION ALERTS
# ============================================================

def test_issue_creation_triggers_production_alert(client, worker_headers):
    """Test that creating an issue log calls Production Service and enriches payload with active assembly stage."""
    mock_prod_response = {
        "Car_ID": 2,
        "Order_ID": 2,
        "Variant_ID": 3,
        "Status": "in_production",
        "progress": [
            {"Section_ID": 1, "Section_Name": "Body Shop", "Completion_Status": "completed"},
            {"Section_ID": 2, "Section_Name": "Paint Shop", "Completion_Status": "completed"},
            {"Section_ID": 3, "Section_Name": "Engine Assembly", "Completion_Status": "completed"},
            {"Section_ID": 4, "Section_Name": "Trim and Chassis", "Completion_Status": "pending"},
            {"Section_ID": 5, "Section_Name": "Final Assembly", "Completion_Status": "pending"},
            {"Section_ID": 6, "Section_Name": "Quality Inspection", "Completion_Status": "pending"}
        ]
    }

    class MockHTTPResponse:
        status = 200
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def read(self):
            return json.dumps(mock_prod_response).encode("utf-8")

    with mock.patch("urllib.request.urlopen", return_value=MockHTTPResponse()):
        res = client.post("/issues", json={
            "car_id": 2,
            "reporter_id": 4,
            "description": "Wiring harness clip snapped on left door pillar."
        }, headers=worker_headers)

        assert res.status_code == 201
        data = res.get_json()
        assert data["Issue_ID"] is not None
        assert data["Car_ID"] == 2
        assert data["Status"] == "open"
        assert "production_context" in data

        prod_ctx = data["production_context"]
        assert prod_ctx["service_status"] == "connected"
        assert prod_ctx["current_section_id"] == 4
        assert prod_ctx["current_section_name"] == "Trim and Chassis"
        assert prod_ctx["car_status"] == "in_production"


def test_issue_creation_offline_fallback(client, worker_headers):
    """Test graceful fallback when Production Service is offline or unreachable."""
    with mock.patch("urllib.request.urlopen", side_effect=urllib.error.URLError("Connection refused")):
        res = client.post("/issues", json={
            "car_id": 3,
            "reporter_id": 4,
            "description": "Paint scratch on rear fender."
        }, headers=worker_headers)

        assert res.status_code == 201
        data = res.get_json()
        assert data["Issue_ID"] is not None
        assert data["production_context"]["service_status"] == "disconnected"
        assert "Production Service unreachable" in data["production_context"]["current_section_name"]


# ============================================================
# 2. AUTHENTICATION & ROLE RESTRICTIONS
# ============================================================

def test_auth_rejection_missing_token(client):
    """Test 401 Unauthorized when token is missing."""
    res = client.get("/orders")
    assert res.status_code == 401
    assert "Missing or invalid Authorization header" in res.get_json()["error"]


def test_auth_rejection_invalid_token(client):
    """Test 401 Unauthorized with malformed or invalid JWT token."""
    res = client.get("/orders", headers={"Authorization": "Bearer invalid.token.value"})
    assert res.status_code == 401
    assert "Unauthorized" in res.get_json()["error"]


def test_order_creation_role_restrictions(client, sales_headers, worker_headers):
    """Test that only Manager and Salesperson can create orders; Factory Worker is rejected."""
    order_payload = {
        "customer_id": 1,
        "variant_id": 2,
        "salesperson_id": 2,
        "order_date": "2026-08-30",
        "status": "pending"
    }

    # 1. Factory Worker blocked with 403 Forbidden
    worker_res = client.post("/orders", json=order_payload, headers=worker_headers)
    assert worker_res.status_code == 403
    assert "Forbidden" in worker_res.get_json()["error"]

    # 2. Salesperson allowed with 201 Created
    sales_res = client.post("/orders", json=order_payload, headers=sales_headers)
    assert sales_res.status_code == 201
    created_order = sales_res.get_json()
    assert created_order["Order_ID"] is not None
    assert created_order["Customer_ID"] == 1


# ============================================================
# 3. SQL INJECTION ATTEMPT HANDLING
# ============================================================

def test_sql_injection_in_query_params_rejected(client, sales_headers):
    """Test that SQL injection in query parameters is safely caught by validators."""
    # Integer query param injection
    res = client.get("/orders?customer_id=1 UNION SELECT 1,2,3,4,5,6--", headers=sales_headers)
    assert res.status_code == 400
    assert "must be an integer" in res.get_json()["error"]

    # Enum status injection
    res2 = client.get("/orders?status=' OR '1'='1", headers=sales_headers)
    assert res2.status_code == 400
    assert "Invalid status" in res2.get_json()["error"]


def test_sql_injection_in_json_payload_neutralized(client, sales_headers):
    """Test that SQL injection in JSON strings is safely parameterized and treated as literal text."""
    injection_text = "Dashboard scratch'; DELETE FROM ORDER_TABLE;--"
    res = client.post("/issues", json={
        "car_id": 1,
        "reporter_id": 2,
        "description": injection_text
    }, headers=sales_headers)
    assert res.status_code == 201
    created = res.get_json()
    assert created["Description"] == injection_text

    # Verify ORDER_TABLE was NOT deleted and still contains existing orders
    orders_res = client.get("/orders", headers=sales_headers)
    assert orders_res.status_code == 200
    assert len(orders_res.get_json()) >= 3
