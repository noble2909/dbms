from app import app
from init_db import init_db

def run_tests():
    # Re-initialize clean test database
    init_db()
    client = app.test_client()

    print("=== 1. Testing /login Endpoint & Role Tokens ===")
    # Login as Manager (Alice)
    res = client.post("/login", json={"email": "alice.manager@carplant.com"})
    assert res.status_code == 200
    manager_token = res.get_json()["access_token"]
    manager_headers = {"Authorization": f"Bearer {manager_token}"}

    # Login as Factory Worker (David)
    res = client.post("/login", json={"email": "david.worker@carplant.com"})
    assert res.status_code == 200
    worker_token = res.get_json()["access_token"]
    worker_headers = {"Authorization": f"Bearer {worker_token}"}

    # Login as Salesperson (Bob)
    res = client.post("/login", json={"email": "bob.sales@autoprime.com"})
    assert res.status_code == 200
    sales_token = res.get_json()["access_token"]
    sales_headers = {"Authorization": f"Bearer {sales_token}"}

    print("[PASS] Tokens generated for Manager, Worker, and Salesperson")

    print("\n=== 2. Testing Authentication & 401 Unauthorized ===")
    res = client.get("/sections")
    assert res.status_code == 401
    assert "Authorization header" in res.get_json()["error"]

    res = client.get("/sections", headers={"Authorization": "Bearer invalid.jwt.token"})
    assert res.status_code == 401
    print("[PASS] 401 Unauthorized properly enforced on unauthenticated requests")

    print("\n=== 3. Testing SECTIONS CRUD & Input Validation ===")
    # Empty section name validation
    res = client.post("/sections", json={"section_name": "   "}, headers=manager_headers)
    assert res.status_code == 400
    assert "at least 1 character" in res.get_json()["error"]
    print("[PASS] Empty section name validation rejected (400 Bad Request)")

    # Overlength section name validation
    res = client.post("/sections", json={"section_name": "A" * 151}, headers=manager_headers)
    assert res.status_code == 400
    assert "cannot exceed 150 characters" in res.get_json()["error"]
    print("[PASS] Over-length section name validation rejected (400 Bad Request)")

    # Non-positive section ID validation (0 is rejected by positive integer check)
    res = client.get("/sections/0", headers=worker_headers)
    assert res.status_code == 400
    assert "positive integer" in res.get_json()["error"]
    print("[PASS] Zero ID rejected by validator (400 Bad Request)")

    # Valid section creation by Manager
    res = client.post("/sections", json={"section_name": "Dyno Testing"}, headers=manager_headers)
    assert res.status_code == 201
    sec_id = res.get_json()["Section_ID"]

    # Delete section
    res = client.delete(f"/sections/{sec_id}", headers=manager_headers)
    assert res.status_code == 200
    print("[PASS] Section CRUD and validation passed")

    print("\n=== 4. Testing CARS Input Validation & CRUD ===")
    # Invalid negative order_id
    res = client.post("/cars", json={"order_id": -10, "variant_id": 2}, headers=worker_headers)
    assert res.status_code == 400
    assert "positive integer" in res.get_json()["error"]

    # Invalid status
    res = client.post("/cars", json={"order_id": 10, "variant_id": 2, "status": "invalid_status"}, headers=worker_headers)
    assert res.status_code == 400
    assert "Invalid status" in res.get_json()["error"]

    # Invalid date format
    res = client.post("/cars", json={"order_id": 10, "variant_id": 2, "production_start_date": "not-a-date"}, headers=worker_headers)
    assert res.status_code == 400
    assert "YYYY-MM-DD" in res.get_json()["error"]
    print("[PASS] Car creation validation rules strictly enforced")

    # Valid car creation
    res = client.post("/cars", json={"order_id": 101, "variant_id": 2}, headers=worker_headers)
    assert res.status_code == 201
    new_car = res.get_json()
    car_id = new_car["Car_ID"]

    # Advance sections to completion
    for stage_idx in range(1, 7):
        res = client.post(f"/cars/{car_id}/advance-section", json={"worker_id": 4}, headers=worker_headers)
        assert res.status_code == 200
    print("[PASS] Car advance-section completed")

    print("\n=== 5. Testing CONCURRENT BATCH SECTION PROGRESS Validation ===")
    # Batch with validation errors
    batch_payload = {
        "updates": [
            {"progress_id": -5, "completion_status": "completed"},
            {"progress_id": 10, "completion_status": "bad_status"},
            {"progress_id": 10, "completion_status": "completed", "completion_date": "bad-date"}
        ]
    }
    res = client.post("/section-progress/batch", json=batch_payload, headers=worker_headers)
    assert res.status_code == 400
    batch_res = res.get_json()
    assert batch_res["failed_count"] == 3
    print("[PASS] Batch update validation accurately reported errors for invalid items")

    print("\n=== 6. Testing Health Check ===")
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "healthy"
    print("[PASS] Public health check verified")

    print("\n==========================================")
    print("ALL PRODUCTION-SERVICE VALIDATION TESTS PASSED!")
    print("==========================================")

if __name__ == "__main__":
    run_tests()
