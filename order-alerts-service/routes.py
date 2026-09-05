import datetime
import sqlite3
from flask import Blueprint, request, jsonify, g
from database import get_db
from production_client import get_car_production_info
from auth import jwt_required, roles_required, generate_jwt, find_user, SAMPLE_USERS
from validators import (
    ValidationError,
    validate_positive_int,
    validate_string,
    validate_iso_date,
    validate_iso_datetime,
    validate_status
)

api_bp = Blueprint("api", __name__)

VALID_ORDER_STATUSES = ("pending", "accepted", "in_production", "completed", "delivered")
VALID_ISSUE_STATUSES = ("open", "resolved")

def row_to_dict(row):
    """Helper to convert sqlite3.Row to dict."""
    if row is None:
        return None
    return dict(row)

def rows_to_list(rows):
    """Helper to convert list of sqlite3.Row objects to list of dicts."""
    return [dict(r) for r in rows]


# ============================================================
# AUTHENTICATION ENDPOINT
# ============================================================

@api_bp.route("/login", methods=["POST"])
def login():
    """
    Authenticate and issue a JWT token.
    Accepts email or role (e.g. 'alice.manager@carplant.com', 'manager', 'factory_worker', 'salesperson').
    """
    data = request.get_json(silent=True) or {}
    raw_ident = data.get("email") or data.get("role") or data.get("username") or data.get("identifier")

    try:
        identifier = validate_string(raw_ident, "email or role identifier", min_len=1, max_len=255)
    except ValidationError as err:
        return jsonify({
            "error": err.message,
            "available_test_accounts": [
                {"email": u["email"], "role": u["role"], "name": u["name"]} for u in SAMPLE_USERS
            ]
        }), 400

    user = find_user(identifier)
    if not user:
        return jsonify({"error": f"User '{identifier}' not found in registered accounts."}), 404

    token = generate_jwt(user)
    return jsonify({
        "access_token": token,
        "token_type": "Bearer",
        "user": user
    }), 200


# ============================================================
# ORDER_TABLE ENDPOINTS
# ============================================================

@api_bp.route("/orders", methods=["GET"])
@jwt_required
def list_orders():
    """List customer orders with optional validated filters."""
    raw_status = request.args.get("status")
    raw_cust = request.args.get("customer_id")
    raw_var = request.args.get("variant_id")
    raw_sales = request.args.get("salesperson_id")

    query = "SELECT Order_ID, Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status FROM ORDER_TABLE WHERE 1=1"
    params = []

    try:
        if raw_status:
            status_filter = validate_status(raw_status, "status", VALID_ORDER_STATUSES)
            query += " AND Status = ?"
            params.append(status_filter)
        if raw_cust:
            customer_filter = validate_positive_int(raw_cust, "customer_id")
            query += " AND Customer_ID = ?"
            params.append(customer_filter)
        if raw_var:
            variant_filter = validate_positive_int(raw_var, "variant_id")
            query += " AND Variant_ID = ?"
            params.append(variant_filter)
        if raw_sales:
            salesperson_filter = validate_positive_int(raw_sales, "salesperson_id")
            query += " AND Salesperson_ID = ?"
            params.append(salesperson_filter)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    query += " ORDER BY Order_ID ASC;"

    db = get_db()
    cursor = db.cursor()
    cursor.execute(query, tuple(params))
    orders = rows_to_list(cursor.fetchall())
    return jsonify(orders), 200


@api_bp.route("/orders/<int:order_id>", methods=["GET"])
@jwt_required
def get_order(order_id):
    """Get single order by ID."""
    try:
        o_id = validate_positive_int(order_id, "order_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        "SELECT Order_ID, Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status FROM ORDER_TABLE WHERE Order_ID = ?;",
        (o_id,)
    )
    order = cursor.fetchone()
    if order is None:
        return jsonify({"error": f"Order with ID {o_id} not found."}), 404
    return jsonify(row_to_dict(order)), 200


@api_bp.route("/orders", methods=["POST"])
@jwt_required
@roles_required("manager", "salesperson")
def create_order():
    """
    Create a new customer order.
    Allowed roles: Manager, Salesperson ONLY. (Factory Worker is forbidden).
    """
    data = request.get_json(silent=True) or {}
    current_user = getattr(g, "current_user", {})

    raw_cust = data.get("customer_id") or data.get("Customer_ID")
    raw_var = data.get("variant_id") or data.get("Variant_ID")
    raw_sales = data.get("salesperson_id") or data.get("Salesperson_ID") or current_user.get("user_id")
    raw_date = data.get("order_date") or data.get("Order_Date")
    raw_status = data.get("status") or data.get("Status") or "pending"

    try:
        customer_id = validate_positive_int(raw_cust, "customer_id", required=True)
        variant_id = validate_positive_int(raw_var, "variant_id", required=True)
        salesperson_id = validate_positive_int(raw_sales, "salesperson_id", required=True)
        status = validate_status(raw_status, "status", VALID_ORDER_STATUSES, required=True)
        order_date = validate_iso_date(raw_date, "order_date", required=False) or datetime.date.today().isoformat()
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO ORDER_TABLE (Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status)
            VALUES (?, ?, ?, ?, ?);
            """,
            (customer_id, variant_id, salesperson_id, str(order_date), str(status))
        )
        db.commit()
        new_id = cursor.lastrowid

        cursor.execute(
            "SELECT Order_ID, Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status FROM ORDER_TABLE WHERE Order_ID = ?;",
            (new_id,)
        )
        created = row_to_dict(cursor.fetchone())
        return jsonify(created), 201

    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/orders/<int:order_id>", methods=["PUT"])
@jwt_required
@roles_required("manager", "salesperson")
def update_order(order_id):
    """Update order attributes (Manager or Salesperson)."""
    data = request.get_json(silent=True) or {}

    try:
        o_id = validate_positive_int(order_id, "order_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Order_ID, Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status FROM ORDER_TABLE WHERE Order_ID = ?;", (o_id,))
    existing = cursor.fetchone()
    if existing is None:
        return jsonify({"error": f"Order with ID {o_id} not found."}), 404

    raw_cust = data.get("customer_id", existing["Customer_ID"])
    raw_var = data.get("variant_id", existing["Variant_ID"])
    raw_sales = data.get("salesperson_id", existing["Salesperson_ID"])
    raw_date = data.get("order_date", existing["Order_Date"])
    raw_status = data.get("status", existing["Status"])

    try:
        customer_id = validate_positive_int(raw_cust, "customer_id", required=True)
        variant_id = validate_positive_int(raw_var, "variant_id", required=True)
        salesperson_id = validate_positive_int(raw_sales, "salesperson_id", required=True)
        status = validate_status(raw_status, "status", VALID_ORDER_STATUSES, required=True)
        order_date = validate_iso_date(raw_date, "order_date", required=True)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    try:
        cursor.execute(
            """
            UPDATE ORDER_TABLE
            SET Customer_ID = ?, Variant_ID = ?, Salesperson_ID = ?, Order_Date = ?, Status = ?
            WHERE Order_ID = ?;
            """,
            (customer_id, variant_id, salesperson_id, str(order_date), str(status), o_id)
        )
        db.commit()

        cursor.execute("SELECT Order_ID, Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status FROM ORDER_TABLE WHERE Order_ID = ?;", (o_id,))
        updated = row_to_dict(cursor.fetchone())
        return jsonify(updated), 200

    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/orders/<int:order_id>", methods=["DELETE"])
@jwt_required
@roles_required("manager", "salesperson")
def delete_order(order_id):
    """Delete an order (Manager or Salesperson)."""
    try:
        o_id = validate_positive_int(order_id, "order_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Order_ID FROM ORDER_TABLE WHERE Order_ID = ?;", (o_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": f"Order with ID {o_id} not found."}), 404

    try:
        cursor.execute("DELETE FROM ORDER_TABLE WHERE Order_ID = ?;", (o_id,))
        db.commit()
        return jsonify({"message": f"Order {o_id} deleted successfully."}), 200
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


# ============================================================
# ISSUE_LOG ENDPOINTS (WITH INTER-SERVICE PRODUCTION LOOKUP)
# ============================================================

@api_bp.route("/issues", methods=["GET"])
@jwt_required
def list_issues():
    """List issue logs with optional validated filters."""
    raw_status = request.args.get("status")
    raw_car = request.args.get("car_id")
    raw_rep = request.args.get("reporter_id")

    query = "SELECT Issue_ID, Car_ID, Reporter_ID, Description, Status, Created_At, Resolved_At FROM ISSUE_LOG WHERE 1=1"
    params = []

    try:
        if raw_status:
            status_filter = validate_status(raw_status, "status", VALID_ISSUE_STATUSES)
            query += " AND Status = ?"
            params.append(status_filter)
        if raw_car:
            car_filter = validate_positive_int(raw_car, "car_id")
            query += " AND Car_ID = ?"
            params.append(car_filter)
        if raw_rep:
            reporter_filter = validate_positive_int(raw_rep, "reporter_id")
            query += " AND Reporter_ID = ?"
            params.append(reporter_filter)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    query += " ORDER BY Issue_ID ASC;"

    db = get_db()
    cursor = db.cursor()
    cursor.execute(query, tuple(params))
    issues = rows_to_list(cursor.fetchall())
    return jsonify(issues), 200


@api_bp.route("/issues/<int:issue_id>", methods=["GET"])
@jwt_required
def get_issue(issue_id):
    """Get single issue log with live production section context."""
    try:
        iss_id = validate_positive_int(issue_id, "issue_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute(
        "SELECT Issue_ID, Car_ID, Reporter_ID, Description, Status, Created_At, Resolved_At FROM ISSUE_LOG WHERE Issue_ID = ?;",
        (iss_id,)
    )
    issue = cursor.fetchone()
    if issue is None:
        return jsonify({"error": f"Issue with ID {iss_id} not found."}), 404

    issue_data = row_to_dict(issue)

    include_context = request.args.get("include_context", "true").lower() in ("true", "1", "yes")
    if include_context:
        issue_data["production_context"] = get_car_production_info(issue_data["Car_ID"])

    return jsonify(issue_data), 200


@api_bp.route("/issues", methods=["POST"])
@jwt_required
def create_issue():
    """
    Create a new issue alert (Authenticated users).
    Inter-service call: Fetches the car's current production section from Production Service.
    """
    data = request.get_json(silent=True) or {}
    current_user = getattr(g, "current_user", {})

    raw_car = data.get("car_id") or data.get("Car_ID")
    raw_rep = data.get("reporter_id") or data.get("Reporter_ID") or current_user.get("user_id")
    raw_desc = data.get("description") or data.get("Description")
    raw_status = data.get("status") or data.get("Status") or "open"
    raw_created = data.get("created_at")
    raw_resolved = data.get("resolved_at")

    try:
        car_id = validate_positive_int(raw_car, "car_id", required=True)
        reporter_id = validate_positive_int(raw_rep, "reporter_id", required=True)
        description = validate_string(raw_desc, "description", min_len=1, max_len=2000, required=True)
        status = validate_status(raw_status, "status", VALID_ISSUE_STATUSES, required=True)
        created_at = validate_iso_datetime(raw_created, "created_at", required=False) or datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        resolved_at = validate_iso_datetime(raw_resolved, "resolved_at", required=False)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    # 1. Inter-service call: Query Production Service for vehicle section context
    prod_context = get_car_production_info(car_id)

    # 2. Insert into SQLite database using parameterized query
    db = get_db()
    cursor = db.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO ISSUE_LOG (Car_ID, Reporter_ID, Description, Status, Created_At, Resolved_At)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (car_id, reporter_id, description, str(status), str(created_at), resolved_at)
        )
        db.commit()
        new_id = cursor.lastrowid

        cursor.execute(
            "SELECT Issue_ID, Car_ID, Reporter_ID, Description, Status, Created_At, Resolved_At FROM ISSUE_LOG WHERE Issue_ID = ?;",
            (new_id,)
        )
        created_issue = row_to_dict(cursor.fetchone())
        created_issue["production_context"] = prod_context

        return jsonify(created_issue), 201

    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/issues/<int:issue_id>", methods=["PUT"])
@jwt_required
def update_issue(issue_id):
    """Update issue details."""
    data = request.get_json(silent=True) or {}

    try:
        iss_id = validate_positive_int(issue_id, "issue_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Issue_ID, Car_ID, Reporter_ID, Description, Status, Created_At, Resolved_At FROM ISSUE_LOG WHERE Issue_ID = ?;", (iss_id,))
    existing = cursor.fetchone()
    if existing is None:
        return jsonify({"error": f"Issue with ID {iss_id} not found."}), 404

    raw_car = data.get("car_id", existing["Car_ID"])
    raw_rep = data.get("reporter_id", existing["Reporter_ID"])
    raw_desc = data.get("description", existing["Description"])
    raw_status = data.get("status", existing["Status"])
    raw_resolved = data.get("resolved_at", existing["Resolved_At"])

    try:
        car_id = validate_positive_int(raw_car, "car_id", required=True)
        reporter_id = validate_positive_int(raw_rep, "reporter_id", required=True)
        description = validate_string(raw_desc, "description", min_len=1, max_len=2000, required=True)
        status = validate_status(raw_status, "status", VALID_ISSUE_STATUSES, required=True)
        resolved_at = validate_iso_datetime(raw_resolved, "resolved_at", required=False)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    if status == "resolved" and not resolved_at:
        resolved_at = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    elif status == "open":
        resolved_at = None

    try:
        cursor.execute(
            """
            UPDATE ISSUE_LOG
            SET Car_ID = ?, Reporter_ID = ?, Description = ?, Status = ?, Resolved_At = ?
            WHERE Issue_ID = ?;
            """,
            (car_id, reporter_id, description, str(status), resolved_at, iss_id)
        )
        db.commit()

        cursor.execute("SELECT Issue_ID, Car_ID, Reporter_ID, Description, Status, Created_At, Resolved_At FROM ISSUE_LOG WHERE Issue_ID = ?;", (iss_id,))
        updated = row_to_dict(cursor.fetchone())
        return jsonify(updated), 200

    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/issues/<int:issue_id>", methods=["DELETE"])
@jwt_required
def delete_issue(issue_id):
    """Delete an issue record."""
    try:
        iss_id = validate_positive_int(issue_id, "issue_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Issue_ID FROM ISSUE_LOG WHERE Issue_ID = ?;", (iss_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": f"Issue with ID {iss_id} not found."}), 404

    try:
        cursor.execute("DELETE FROM ISSUE_LOG WHERE Issue_ID = ?;", (iss_id,))
        db.commit()
        return jsonify({"message": f"Issue {iss_id} deleted successfully."}), 200
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500
