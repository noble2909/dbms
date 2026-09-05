import os
import sys
import pytest

# Ensure production-service root is in Python path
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
# 1. SECTION PROGRESS UPDATES (SINGLE AND BATCH/CONCURRENT)
# ============================================================

def test_single_section_progress_update(client, worker_headers):
    """Test single section progress update and step advancement state machine."""
    # 1. Update progress record #1 directly
    res = client.put("/progress/1", json={
        "completion_status": "completed",
        "worker_id": 4,
        "completion_date": "2026-08-30"
    }, headers=worker_headers)
    assert res.status_code == 200
    data = res.get_json()
    assert data["Completion_Status"] == "completed"
    assert data["Worker_ID"] == 4
    assert data["Completion_Date"] == "2026-08-30"

    # 2. Advance car #2 section sequentially via /advance-section
    adv_res = client.post("/cars/2/advance-section", json={"worker_id": 5}, headers=worker_headers)
    assert adv_res.status_code == 200
    adv_data = adv_res.get_json()
    assert adv_data["car_id"] == 2
    assert adv_data["advanced_section"]["completion_status"] == "completed"
    assert adv_data["advanced_section"]["worker_id"] == 5
    assert adv_data["next_section"] is not None


def test_concurrent_batch_section_progress_update(client, worker_headers):
    """Test concurrent batch update of SECTION_PROGRESS via ThreadPoolExecutor."""
    batch_payload = {
        "updates": [
            {"progress_id": 8, "completion_status": "completed", "worker_id": 4, "completion_date": "2026-08-30"},
            {"progress_id": 9, "completion_status": "completed", "worker_id": 5, "completion_date": "2026-08-30"},
            {"progress_id": 10, "completion_status": "completed", "worker_id": 6, "completion_date": "2026-08-30"},
            {"progress_id": 11, "completion_status": "completed", "worker_id": 4, "completion_date": "2026-08-30"}
        ]
    }
    res = client.post("/section-progress/batch", json=batch_payload, headers=worker_headers)
    assert res.status_code == 200
    res_data = res.get_json()
    assert res_data["total_received"] == 4
    assert res_data["successful_count"] == 4
    assert res_data["failed_count"] == 0

    # Verify all records were committed in SQLite
    for pid in [8, 9, 10, 11]:
        prog_res = client.get(f"/progress/{pid}", headers=worker_headers)
        assert prog_res.status_code == 200
        assert prog_res.get_json()["Completion_Status"] == "completed"


def test_batch_partial_failure_handling(client, worker_headers):
    """Test that batch processing handles partial errors gracefully without failing valid items."""
    batch_payload = {
        "updates": [
            {"progress_id": 7, "completion_status": "completed", "worker_id": 4},
            {"progress_id": 99999, "completion_status": "completed"},  # Non-existent ID
            {"progress_id": "invalid_id", "completion_status": "completed"}  # Malformed ID
        ]
    }
    res = client.post("/section-progress/batch", json=batch_payload, headers=worker_headers)
    assert res.status_code == 207  # Multi-Status
    data = res.get_json()
    assert data["successful_count"] == 1
    assert data["failed_count"] == 2


# ============================================================
# 2. AUTHENTICATION & AUTHORIZATION REJECTION
# ============================================================

def test_auth_rejection_missing_token(client):
    """Test 401 Unauthorized when Authorization header is missing."""
    res = client.get("/cars")
    assert res.status_code == 401
    assert "Missing or invalid Authorization header" in res.get_json()["error"]


def test_auth_rejection_invalid_token(client):
    """Test 401 Unauthorized when an invalid or malformed Bearer token is sent."""
    # Malformed token
    res = client.get("/cars", headers={"Authorization": "Bearer not-a-valid-jwt"})
    assert res.status_code == 401
    assert "Unauthorized" in res.get_json()["error"]

    # Forged signature
    fake_token = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJ1c2VyX2lkIjoxLCJyb2xlIjoibWFuYWdlciJ9.fake_signature_bytes"
    res2 = client.get("/cars", headers={"Authorization": f"Bearer {fake_token}"})
    assert res2.status_code == 401


def test_role_authorization_forbidden_for_salesperson(client, sales_headers):
    """Test 403 Forbidden when Salesperson attempts to mutate production data."""
    # Attempt to create car
    res = client.post("/cars", json={"order_id": 101, "variant_id": 2}, headers=sales_headers)
    assert res.status_code == 403
    assert "Forbidden" in res.get_json()["error"]

    # Attempt to advance section
    res2 = client.post("/cars/1/advance-section", json={"worker_id": 2}, headers=sales_headers)
    assert res2.status_code == 403

    # Attempt batch progress update
    res3 = client.post("/section-progress/batch", json={"updates": [{"progress_id": 1, "completion_status": "completed"}]}, headers=sales_headers)
    assert res3.status_code == 403


# ============================================================
# 3. SQL INJECTION ATTEMPT HANDLING
# ============================================================

def test_sql_injection_in_query_params_rejected(client, worker_headers):
    """Test that SQL injection attacks in query parameter filters are safely rejected or bound."""
    # 1. SQL injection in status filter
    res = client.get("/cars?status=' OR '1'='1", headers=worker_headers)
    assert res.status_code == 400
    assert "Invalid status" in res.get_json()["error"]

    # 2. SQL injection in integer order_id filter
    res2 = client.get("/cars?order_id=1; DROP TABLE CAR_PRODUCTION;--", headers=worker_headers)
    assert res2.status_code == 400
    assert "must be an integer" in res2.get_json()["error"]


def test_sql_injection_in_json_payload_neutralized(client, manager_headers):
    """Test that SQL injection payloads in JSON values are treated as literal text and cannot execute SQL."""
    injection_payload = "Body Shop'; DROP TABLE PRODUCTION_SECTION;--"
    res = client.post("/sections", json={"section_name": injection_payload}, headers=manager_headers)
    assert res.status_code == 201
    created_sec = res.get_json()
    assert created_sec["Section_Name"] == injection_payload

    # Verify PRODUCTION_SECTION table is completely intact and contains the literal string
    sec_res = client.get(f"/sections/{created_sec['Section_ID']}", headers=manager_headers)
    assert sec_res.status_code == 200
    assert sec_res.get_json()["Section_Name"] == injection_payload

    # Clean up
    client.delete(f"/sections/{created_sec['Section_ID']}", headers=manager_headers)
