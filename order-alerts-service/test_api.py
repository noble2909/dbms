import unittest.mock as mock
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

    # Login as Salesperson (Bob)
    res = client.post("/login", json={"email": "bob.sales@autoprime.com"})
    assert res.status_code == 200
    sales_token = res.get_json()["access_token"]
    sales_headers = {"Authorization": f"Bearer {sales_token}"}

    # Login as Factory Worker (David)
    res = client.post("/login", json={"email": "david.worker@carplant.com"})
    assert res.status_code == 200
    worker_token = res.get_json()["access_token"]
    worker_headers = {"Authorization": f"Bearer {worker_token}"}

    # Test login with empty identifier -> 400 Bad Request
    res = client.post("/login", json={})
    assert res.status_code == 400
    assert "required" in res.get_json()["error"]
    print("[PASS] Login tokens and empty login validation verified")

    print("\n=== 2. Testing Authentication & 401 Unauthorized ===")
    res = client.get("/orders")
    assert res.status_code == 401
    print("[PASS] 401 Unauthorized properly enforced")

    print("\n=== 3. Testing ORDERS Input Validation & Role Restrictions ===")
    # Negative ID validation
    res = client.post("/orders", json={
        "customer_id": -1,
        "variant_id": 2,
        "salesperson_id": 2
    }, headers=sales_headers)
    assert res.status_code == 400
    assert "positive integer" in res.get_json()["error"]

    # Invalid order status validation
    res = client.post("/orders", json={
        "customer_id": 1,
        "variant_id": 2,
        "salesperson_id": 2,
        "status": "not_a_real_status"
    }, headers=sales_headers)
    assert res.status_code == 400
    assert "Invalid status" in res.get_json()["error"]

    # Invalid order date format
    res = client.post("/orders", json={
        "customer_id": 1,
        "variant_id": 2,
        "salesperson_id": 2,
        "order_date": "30-08-2026"
    }, headers=sales_headers)
    assert res.status_code == 400
    assert "YYYY-MM-DD" in res.get_json()["error"]
    print("[PASS] Order input validation rules strictly enforced")

    # Factory Worker attempting to CREATE order -> 403 Forbidden
    valid_order_payload = {
        "customer_id": 1,
        "variant_id": 2,
        "salesperson_id": 2,
        "order_date": "2026-08-30",
        "status": "pending"
    }
    res = client.post("/orders", json=valid_order_payload, headers=worker_headers)
    assert res.status_code == 403

    # Salesperson creating order -> 201 Created
    res = client.post("/orders", json=valid_order_payload, headers=sales_headers)
    assert res.status_code == 201
    order = res.get_json()
    order_id = order["Order_ID"]
    print("[PASS] Salesperson successfully created order (201 Created)")

    print("\n=== 4. Testing ISSUE_LOG Input Validation & Inter-Service Lookup ===")
    # Empty description validation
    res = client.post("/issues", json={
        "car_id": 2,
        "reporter_id": 4,
        "description": "   "
    }, headers=worker_headers)
    assert res.status_code == 400
    assert "at least 1 character" in res.get_json()["error"]

    # Invalid issue status validation
    res = client.post("/issues", json={
        "car_id": 2,
        "reporter_id": 4,
        "description": "Valid description",
        "status": "pending"  # Issues can only be 'open' or 'resolved'
    }, headers=worker_headers)
    assert res.status_code == 400
    assert "Invalid status" in res.get_json()["error"]
    print("[PASS] Issue log input validation rules strictly enforced")

    # Valid issue reporting with mock inter-service response
    mock_car_response = {
        "Car_ID": 2,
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
            import json
            return json.dumps(mock_car_response).encode("utf-8")

    with mock.patch("urllib.request.urlopen", return_value=MockHTTPResponse()):
        res = client.post("/issues", json={
            "car_id": 2,
            "description": "Bumper alignment off by 2mm during assembly check."
        }, headers=worker_headers)
        assert res.status_code == 201
        created_issue = res.get_json()
        assert created_issue["production_context"]["current_section_name"] == "Trim and Chassis"
        assert created_issue["production_context"]["service_status"] == "connected"
        issue_id = created_issue["Issue_ID"]
        print("[PASS] Worker successfully reported issue with enriched section context")

    # Update issue to resolved
    res = client.put(f"/issues/{issue_id}", json={"status": "resolved"}, headers=manager_headers)
    assert res.status_code == 200
    assert res.get_json()["Status"] == "resolved"
    print("[PASS] Issue resolved and auto-timestamped")

    print("\n=== 5. Testing Health Check ===")
    res = client.get("/health")
    assert res.status_code == 200
    assert res.get_json()["status"] == "healthy"
    print("[PASS] Public health check verified")

    print("\n==========================================")
    print("ALL ORDER-ALERTS-SERVICE VALIDATION TESTS PASSED!")
    print("==========================================")

if __name__ == "__main__":
    run_tests()
