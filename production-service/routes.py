import concurrent.futures
import datetime
import sqlite3
from flask import Blueprint, request, jsonify, g
from config import Config
from database import get_db
from auth import jwt_required, roles_required, generate_jwt, find_user, SAMPLE_USERS
from validators import (
    ValidationError,
    validate_positive_int,
    validate_string,
    validate_iso_date,
    validate_status,
    validate_boolean
)

api_bp = Blueprint("api", __name__)

VALID_PROGRESS_STATUSES = ("pending", "completed", "failed")
VALID_CAR_STATUSES = ("in_production", "completed")

def row_to_dict(row):
    """Helper to convert sqlite3.Row to a standard python dict."""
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
# PRODUCTION_SECTION ENDPOINTS
# ============================================================

@api_bp.route("/sections", methods=["GET"])
@jwt_required
def list_sections():
    """List all production sections ordered by Section_ID."""
    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT Section_ID, Section_Name FROM PRODUCTION_SECTION ORDER BY Section_ID ASC;")
    sections = rows_to_list(cursor.fetchall())
    return jsonify(sections), 200


@api_bp.route("/sections/<int:section_id>", methods=["GET"])
@jwt_required
def get_section(section_id):
    """Get a single production section by ID."""
    try:
        sec_id = validate_positive_int(section_id, "section_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()
    cursor.execute("SELECT Section_ID, Section_Name FROM PRODUCTION_SECTION WHERE Section_ID = ?;", (sec_id,))
    section = cursor.fetchone()
    if section is None:
        return jsonify({"error": f"Section with ID {sec_id} not found."}), 404
    return jsonify(row_to_dict(section)), 200


@api_bp.route("/sections", methods=["POST"])
@jwt_required
@roles_required("manager")
def create_section():
    """Create a new production section (Manager only)."""
    data = request.get_json(silent=True) or {}
    raw_name = data.get("section_name") or data.get("Section_Name")

    try:
        section_name = validate_string(raw_name, "section_name", min_len=1, max_len=150)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    try:
        cursor.execute("INSERT INTO PRODUCTION_SECTION (Section_Name) VALUES (?);", (section_name,))
        db.commit()
        new_id = cursor.lastrowid
        cursor.execute("SELECT Section_ID, Section_Name FROM PRODUCTION_SECTION WHERE Section_ID = ?;", (new_id,))
        created = row_to_dict(cursor.fetchone())
        return jsonify(created), 201
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify({"error": f"Section with name '{section_name}' already exists."}), 409
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/sections/<int:section_id>", methods=["PUT"])
@jwt_required
@roles_required("manager")
def update_section(section_id):
    """Update an existing production section name (Manager only)."""
    data = request.get_json(silent=True) or {}
    raw_name = data.get("section_name") or data.get("Section_Name")

    try:
        sec_id = validate_positive_int(section_id, "section_id")
        section_name = validate_string(raw_name, "section_name", min_len=1, max_len=150)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Section_ID FROM PRODUCTION_SECTION WHERE Section_ID = ?;", (sec_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": f"Section with ID {sec_id} not found."}), 404

    try:
        cursor.execute("UPDATE PRODUCTION_SECTION SET Section_Name = ? WHERE Section_ID = ?;", (section_name, sec_id))
        db.commit()
        cursor.execute("SELECT Section_ID, Section_Name FROM PRODUCTION_SECTION WHERE Section_ID = ?;", (sec_id,))
        updated = row_to_dict(cursor.fetchone())
        return jsonify(updated), 200
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify({"error": f"Section with name '{section_name}' already exists."}), 409
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/sections/<int:section_id>", methods=["DELETE"])
@jwt_required
@roles_required("manager")
def delete_section(section_id):
    """Delete a production section (Manager only)."""
    try:
        sec_id = validate_positive_int(section_id, "section_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Section_ID FROM PRODUCTION_SECTION WHERE Section_ID = ?;", (sec_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": f"Section with ID {sec_id} not found."}), 404

    try:
        cursor.execute("DELETE FROM PRODUCTION_SECTION WHERE Section_ID = ?;", (sec_id,))
        db.commit()
        return jsonify({"message": f"Section {sec_id} deleted successfully."}), 200
    except sqlite3.IntegrityError as exc:
        db.rollback()
        return jsonify({"error": "Cannot delete section because it is referenced by existing progress records.", "detail": str(exc)}), 409
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


# ============================================================
# CAR_PRODUCTION ENDPOINTS
# ============================================================

@api_bp.route("/cars", methods=["GET"])
@jwt_required
def list_cars():
    """List cars with optional validated status, order, and variant filters."""
    raw_status = request.args.get("status")
    raw_order = request.args.get("order_id")
    raw_variant = request.args.get("variant_id")

    query = "SELECT Car_ID, Order_ID, Variant_ID, Production_Start_Date, Status FROM CAR_PRODUCTION WHERE 1=1"
    params = []

    try:
        if raw_status:
            status_filter = validate_status(raw_status, "status", VALID_CAR_STATUSES)
            query += " AND Status = ?"
            params.append(status_filter)
        if raw_order:
            order_filter = validate_positive_int(raw_order, "order_id")
            query += " AND Order_ID = ?"
            params.append(order_filter)
        if raw_variant:
            variant_filter = validate_positive_int(raw_variant, "variant_id")
            query += " AND Variant_ID = ?"
            params.append(variant_filter)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    query += " ORDER BY Car_ID ASC;"

    db = get_db()
    cursor = db.cursor()
    cursor.execute(query, tuple(params))
    cars = rows_to_list(cursor.fetchall())
    return jsonify(cars), 200


@api_bp.route("/cars/<int:car_id>", methods=["GET"])
@jwt_required
def get_car(car_id):
    """Get single car production record along with its section progress stages."""
    try:
        c_id = validate_positive_int(car_id, "car_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute(
        "SELECT Car_ID, Order_ID, Variant_ID, Production_Start_Date, Status FROM CAR_PRODUCTION WHERE Car_ID = ?;",
        (c_id,)
    )
    car = cursor.fetchone()
    if car is None:
        return jsonify({"error": f"Car with ID {c_id} not found."}), 404

    car_data = row_to_dict(car)

    # Fetch attached section progress details
    cursor.execute(
        """
        SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Worker_ID, sp.Completion_Status, sp.Completion_Date
        FROM SECTION_PROGRESS sp
        JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
        WHERE sp.Car_ID = ?
        ORDER BY sp.Section_ID ASC;
        """,
        (c_id,)
    )
    car_data["progress"] = rows_to_list(cursor.fetchall())
    return jsonify(car_data), 200


@api_bp.route("/cars", methods=["POST"])
@jwt_required
@roles_required("manager", "factory_worker")
def create_car():
    """Create a new car production record (Manager or Factory Worker)."""
    data = request.get_json(silent=True) or {}

    raw_order_id = data.get("order_id") or data.get("Order_ID")
    raw_variant_id = data.get("variant_id") or data.get("Variant_ID")
    raw_start_date = data.get("production_start_date") or data.get("Production_Start_Date")
    raw_status = data.get("status") or data.get("Status") or "in_production"
    raw_auto_init = data.get("auto_init_sections", True)

    try:
        order_id = validate_positive_int(raw_order_id, "order_id", required=True)
        variant_id = validate_positive_int(raw_variant_id, "variant_id", required=True)
        status = validate_status(raw_status, "status", VALID_CAR_STATUSES, required=True)
        start_date = validate_iso_date(raw_start_date, "production_start_date", required=False) or datetime.date.today().isoformat()
        auto_init_sections = validate_boolean(raw_auto_init, "auto_init_sections", default=True)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    try:
        cursor.execute(
            """
            INSERT INTO CAR_PRODUCTION (Order_ID, Variant_ID, Production_Start_Date, Status)
            VALUES (?, ?, ?, ?);
            """,
            (order_id, variant_id, str(start_date), str(status))
        )
        new_car_id = cursor.lastrowid

        if auto_init_sections:
            cursor.execute("SELECT Section_ID FROM PRODUCTION_SECTION ORDER BY Section_ID ASC;")
            sections = cursor.fetchall()
            for sec in sections:
                cursor.execute(
                    """
                    INSERT INTO SECTION_PROGRESS (Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date)
                    VALUES (?, ?, ?, 'pending', NULL);
                    """,
                    (new_car_id, sec["Section_ID"], 0)
                )

        db.commit()

        cursor.execute(
            "SELECT Car_ID, Order_ID, Variant_ID, Production_Start_Date, Status FROM CAR_PRODUCTION WHERE Car_ID = ?;",
            (new_car_id,)
        )
        created_car = row_to_dict(cursor.fetchone())

        cursor.execute(
            """
            SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Worker_ID, sp.Completion_Status, sp.Completion_Date
            FROM SECTION_PROGRESS sp
            JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
            WHERE sp.Car_ID = ?
            ORDER BY sp.Section_ID ASC;
            """,
            (new_car_id,)
        )
        created_car["progress"] = rows_to_list(cursor.fetchall())
        return jsonify(created_car), 201

    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/cars/<int:car_id>", methods=["PUT"])
@jwt_required
@roles_required("manager", "factory_worker")
def update_car(car_id):
    """Update car production attributes (Manager or Factory Worker)."""
    data = request.get_json(silent=True) or {}

    try:
        c_id = validate_positive_int(car_id, "car_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Car_ID, Order_ID, Variant_ID, Production_Start_Date, Status FROM CAR_PRODUCTION WHERE Car_ID = ?;", (c_id,))
    existing = cursor.fetchone()
    if existing is None:
        return jsonify({"error": f"Car with ID {c_id} not found."}), 404

    raw_order_id = data.get("order_id", existing["Order_ID"])
    raw_variant_id = data.get("variant_id", existing["Variant_ID"])
    raw_start_date = data.get("production_start_date", existing["Production_Start_Date"])
    raw_status = data.get("status", existing["Status"])

    try:
        order_id = validate_positive_int(raw_order_id, "order_id", required=True)
        variant_id = validate_positive_int(raw_variant_id, "variant_id", required=True)
        status = validate_status(raw_status, "status", VALID_CAR_STATUSES, required=True)
        start_date = validate_iso_date(raw_start_date, "production_start_date", required=True)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    try:
        cursor.execute(
            """
            UPDATE CAR_PRODUCTION
            SET Order_ID = ?, Variant_ID = ?, Production_Start_Date = ?, Status = ?
            WHERE Car_ID = ?;
            """,
            (order_id, variant_id, str(start_date), str(status), c_id)
        )
        db.commit()

        cursor.execute("SELECT Car_ID, Order_ID, Variant_ID, Production_Start_Date, Status FROM CAR_PRODUCTION WHERE Car_ID = ?;", (c_id,))
        updated = row_to_dict(cursor.fetchone())
        return jsonify(updated), 200
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/cars/<int:car_id>", methods=["DELETE"])
@jwt_required
@roles_required("manager", "factory_worker")
def delete_car(car_id):
    """Delete a car production record (Manager or Factory Worker)."""
    try:
        c_id = validate_positive_int(car_id, "car_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Car_ID FROM CAR_PRODUCTION WHERE Car_ID = ?;", (c_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": f"Car with ID {c_id} not found."}), 404

    try:
        cursor.execute("DELETE FROM CAR_PRODUCTION WHERE Car_ID = ?;", (c_id,))
        db.commit()
        return jsonify({"message": f"Car {c_id} and associated progress records deleted successfully."}), 200
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


# ============================================================
# ADVANCE CAR PRODUCTION SECTION
# ============================================================

@api_bp.route("/cars/<int:car_id>/advance-section", methods=["POST"])
@jwt_required
@roles_required("manager", "factory_worker")
def advance_car_section(car_id):
    """Advance a car through its production assembly sections."""
    data = request.get_json(silent=True) or {}
    current_user = getattr(g, "current_user", {})

    raw_worker_id = data.get("worker_id") or current_user.get("user_id", 0)
    raw_date = data.get("completion_date")
    raw_status = data.get("completion_status", "completed")
    raw_target_sec = data.get("section_id")

    try:
        c_id = validate_positive_int(car_id, "car_id")
        worker_id = validate_positive_int(raw_worker_id, "worker_id", required=False, allow_zero=True) or 0
        completion_status = validate_status(raw_status, "completion_status", VALID_PROGRESS_STATUSES)
        completion_date = validate_iso_date(raw_date, "completion_date", required=False) or datetime.date.today().isoformat()
        target_section_id = validate_positive_int(raw_target_sec, "section_id", required=False)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Car_ID, Status FROM CAR_PRODUCTION WHERE Car_ID = ?;", (c_id,))
    car = cursor.fetchone()
    if car is None:
        return jsonify({"error": f"Car with ID {c_id} not found."}), 404

    if car["Status"] == "completed" and completion_status == "completed":
        return jsonify({
            "message": f"Car {c_id} is already completely manufactured (Status: completed).",
            "car_id": c_id,
            "car_status": "completed"
        }), 400

    cursor.execute("SELECT COUNT(*) as count FROM SECTION_PROGRESS WHERE Car_ID = ?;", (c_id,))
    if cursor.fetchone()["count"] == 0:
        cursor.execute("SELECT Section_ID FROM PRODUCTION_SECTION ORDER BY Section_ID ASC;")
        all_sections = cursor.fetchall()
        for sec in all_sections:
            cursor.execute(
                """
                INSERT INTO SECTION_PROGRESS (Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date)
                VALUES (?, ?, ?, 'pending', NULL);
                """,
                (c_id, sec["Section_ID"], 0)
            )

    if target_section_id is not None:
        cursor.execute(
            """
            SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Completion_Status
            FROM SECTION_PROGRESS sp
            JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
            WHERE sp.Car_ID = ? AND sp.Section_ID = ?;
            """,
            (c_id, target_section_id)
        )
    else:
        cursor.execute(
            """
            SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Completion_Status
            FROM SECTION_PROGRESS sp
            JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
            WHERE sp.Car_ID = ? AND sp.Completion_Status != 'completed'
            ORDER BY sp.Section_ID ASC
            LIMIT 1;
            """,
            (c_id,)
        )

    target_step = cursor.fetchone()
    if target_step is None:
        cursor.execute("UPDATE CAR_PRODUCTION SET Status = 'completed' WHERE Car_ID = ?;", (c_id,))
        db.commit()
        return jsonify({
            "message": f"All production sections for Car {c_id} are already completed.",
            "car_id": c_id,
            "car_status": "completed"
        }), 200

    progress_id = target_step["Progress_ID"]
    cursor.execute(
        """
        UPDATE SECTION_PROGRESS
        SET Completion_Status = ?, Worker_ID = ?, Completion_Date = ?
        WHERE Progress_ID = ?;
        """,
        (completion_status, worker_id, str(completion_date) if completion_status == "completed" else None, progress_id)
    )

    cursor.execute(
        "SELECT COUNT(*) as pending_count FROM SECTION_PROGRESS WHERE Car_ID = ? AND Completion_Status != 'completed';",
        (c_id,)
    )
    pending_count = cursor.fetchone()["pending_count"]

    all_done = (pending_count == 0)
    final_car_status = "completed" if all_done else "in_production"

    cursor.execute("UPDATE CAR_PRODUCTION SET Status = ? WHERE Car_ID = ?;", (final_car_status, c_id))
    db.commit()

    cursor.execute(
        """
        SELECT sp.Progress_ID, sp.Section_ID, ps.Section_Name, sp.Completion_Status
        FROM SECTION_PROGRESS sp
        JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
        WHERE sp.Car_ID = ? AND sp.Completion_Status != 'completed'
        ORDER BY sp.Section_ID ASC
        LIMIT 1;
        """,
        (c_id,)
    )
    next_step = row_to_dict(cursor.fetchone())

    return jsonify({
        "message": f"Advanced section '{target_step['Section_Name']}' to '{completion_status}'.",
        "car_id": c_id,
        "car_status": final_car_status,
        "advanced_section": {
            "progress_id": progress_id,
            "section_id": target_step["Section_ID"],
            "section_name": target_step["Section_Name"],
            "worker_id": worker_id,
            "completion_status": completion_status,
            "completion_date": completion_date if completion_status == "completed" else None
        },
        "next_section": next_step,
        "all_sections_completed": all_done
    }), 200


# ============================================================
# SECTION_PROGRESS ENDPOINTS (CRUD)
# ============================================================

@api_bp.route("/progress", methods=["GET"])
@jwt_required
def list_progress():
    """List section progress records with optional validated filters."""
    raw_car_id = request.args.get("car_id")
    raw_sec_id = request.args.get("section_id")
    raw_worker_id = request.args.get("worker_id")
    raw_status = request.args.get("completion_status") or request.args.get("status")

    query = """
        SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Worker_ID, sp.Completion_Status, sp.Completion_Date
        FROM SECTION_PROGRESS sp
        JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
        WHERE 1=1
    """
    params = []

    try:
        if raw_car_id:
            query += " AND sp.Car_ID = ?"
            params.append(validate_positive_int(raw_car_id, "car_id"))
        if raw_sec_id:
            query += " AND sp.Section_ID = ?"
            params.append(validate_positive_int(raw_sec_id, "section_id"))
        if raw_worker_id:
            query += " AND sp.Worker_ID = ?"
            params.append(validate_positive_int(raw_worker_id, "worker_id", allow_zero=True))
        if raw_status:
            query += " AND sp.Completion_Status = ?"
            params.append(validate_status(raw_status, "completion_status", VALID_PROGRESS_STATUSES))
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    query += " ORDER BY sp.Car_ID ASC, sp.Section_ID ASC;"

    db = get_db()
    cursor = db.cursor()
    cursor.execute(query, tuple(params))
    records = rows_to_list(cursor.fetchall())
    return jsonify(records), 200


@api_bp.route("/progress/<int:progress_id>", methods=["GET"])
@jwt_required
def get_progress(progress_id):
    """Get a single progress record by ID."""
    try:
        prog_id = validate_positive_int(progress_id, "progress_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()
    cursor.execute(
        """
        SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Worker_ID, sp.Completion_Status, sp.Completion_Date
        FROM SECTION_PROGRESS sp
        JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
        WHERE sp.Progress_ID = ?;
        """,
        (prog_id,)
    )
    record = cursor.fetchone()
    if record is None:
        return jsonify({"error": f"Progress record with ID {prog_id} not found."}), 404
    return jsonify(row_to_dict(record)), 200


@api_bp.route("/progress", methods=["POST"])
@jwt_required
@roles_required("manager", "factory_worker")
def create_progress():
    """Create a new section progress record (Manager or Factory Worker)."""
    data = request.get_json(silent=True) or {}
    current_user = getattr(g, "current_user", {})

    raw_car_id = data.get("car_id") or data.get("Car_ID")
    raw_sec_id = data.get("section_id") or data.get("Section_ID")
    raw_worker_id = data.get("worker_id") or current_user.get("user_id", 0)
    raw_status = data.get("completion_status", "pending")
    raw_date = data.get("completion_date")

    try:
        car_id = validate_positive_int(raw_car_id, "car_id", required=True)
        section_id = validate_positive_int(raw_sec_id, "section_id", required=True)
        worker_id = validate_positive_int(raw_worker_id, "worker_id", required=False, allow_zero=True) or 0
        status = validate_status(raw_status, "completion_status", VALID_PROGRESS_STATUSES)
        date = validate_iso_date(raw_date, "completion_date", required=False)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Car_ID FROM CAR_PRODUCTION WHERE Car_ID = ?;", (car_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": f"Car with ID {car_id} not found."}), 404

    cursor.execute("SELECT Section_ID FROM PRODUCTION_SECTION WHERE Section_ID = ?;", (section_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": f"Section with ID {section_id} not found."}), 404

    try:
        cursor.execute(
            """
            INSERT INTO SECTION_PROGRESS (Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date)
            VALUES (?, ?, ?, ?, ?);
            """,
            (car_id, section_id, worker_id, status, date)
        )
        db.commit()
        new_id = cursor.lastrowid

        cursor.execute(
            """
            SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Worker_ID, sp.Completion_Status, sp.Completion_Date
            FROM SECTION_PROGRESS sp
            JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
            WHERE sp.Progress_ID = ?;
            """,
            (new_id,)
        )
        return jsonify(row_to_dict(cursor.fetchone())), 201
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/progress/<int:progress_id>", methods=["PUT"])
@jwt_required
@roles_required("manager", "factory_worker")
def update_progress(progress_id):
    """Update progress record (Manager or Factory Worker)."""
    data = request.get_json(silent=True) or {}

    try:
        prog_id = validate_positive_int(progress_id, "progress_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Progress_ID, Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date FROM SECTION_PROGRESS WHERE Progress_ID = ?;", (prog_id,))
    existing = cursor.fetchone()
    if existing is None:
        return jsonify({"error": f"Progress record with ID {prog_id} not found."}), 404

    raw_car_id = data.get("car_id", existing["Car_ID"])
    raw_sec_id = data.get("section_id", existing["Section_ID"])
    raw_worker_id = data.get("worker_id", existing["Worker_ID"])
    raw_status = data.get("completion_status", existing["Completion_Status"])
    raw_date = data.get("completion_date", existing["Completion_Date"])

    try:
        car_id = validate_positive_int(raw_car_id, "car_id", required=True)
        section_id = validate_positive_int(raw_sec_id, "section_id", required=True)
        worker_id = validate_positive_int(raw_worker_id, "worker_id", required=False, allow_zero=True) or 0
        status = validate_status(raw_status, "completion_status", VALID_PROGRESS_STATUSES, required=True)
        date = validate_iso_date(raw_date, "completion_date", required=False)
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    try:
        cursor.execute(
            """
            UPDATE SECTION_PROGRESS
            SET Car_ID = ?, Section_ID = ?, Worker_ID = ?, Completion_Status = ?, Completion_Date = ?
            WHERE Progress_ID = ?;
            """,
            (car_id, section_id, worker_id, status, date, prog_id)
        )
        db.commit()

        cursor.execute(
            """
            SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Worker_ID, sp.Completion_Status, sp.Completion_Date
            FROM SECTION_PROGRESS sp
            JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
            WHERE sp.Progress_ID = ?;
            """,
            (prog_id,)
        )
        return jsonify(row_to_dict(cursor.fetchone())), 200
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


@api_bp.route("/progress/<int:progress_id>", methods=["DELETE"])
@jwt_required
@roles_required("manager", "factory_worker")
def delete_progress(progress_id):
    """Delete a section progress record (Manager or Factory Worker)."""
    try:
        prog_id = validate_positive_int(progress_id, "progress_id")
    except ValidationError as err:
        return jsonify({"error": err.message}), 400

    db = get_db()
    cursor = db.cursor()

    cursor.execute("SELECT Progress_ID FROM SECTION_PROGRESS WHERE Progress_ID = ?;", (prog_id,))
    if cursor.fetchone() is None:
        return jsonify({"error": f"Progress record with ID {prog_id} not found."}), 404

    try:
        cursor.execute("DELETE FROM SECTION_PROGRESS WHERE Progress_ID = ?;", (prog_id,))
        db.commit()
        return jsonify({"message": f"Progress record {prog_id} deleted successfully."}), 200
    except Exception as exc:
        db.rollback()
        return jsonify({"error": str(exc)}), 500


# ============================================================
# CONCURRENT BATCH SECTION PROGRESS UPDATES (ThreadPoolExecutor)
# ============================================================

def _process_single_progress_update(item: dict, db_path) -> dict:
    """
    Worker task executed within a thread pool worker.
    Uses its own dedicated SQLite connection for thread safety.
    """
    if not isinstance(item, dict):
        return {
            "progress_id": None,
            "status": "error",
            "error": "Update item must be a JSON object."
        }

    raw_progress_id = item.get("progress_id") or item.get("Progress_ID")
    try:
        progress_id = validate_positive_int(raw_progress_id, "progress_id", required=True)
    except ValidationError as err:
        return {
            "progress_id": raw_progress_id,
            "status": "error",
            "error": err.message
        }

    conn = None
    try:
        conn = sqlite3.connect(
            db_path,
            timeout=20.0,
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        cursor = conn.cursor()

        # 1. Check if progress record exists
        cursor.execute(
            """
            SELECT Progress_ID, Car_ID, Section_ID, Worker_ID, Completion_Status, Completion_Date
            FROM SECTION_PROGRESS
            WHERE Progress_ID = ?;
            """,
            (progress_id,)
        )
        existing = cursor.fetchone()
        if existing is None:
            return {
                "progress_id": progress_id,
                "status": "error",
                "error": f"Progress record with ID {progress_id} not found."
            }

        # 2. Extract and validate parameters
        car_id = existing["Car_ID"]
        raw_worker = item.get("worker_id", existing["Worker_ID"])
        raw_status = item.get("completion_status", existing["Completion_Status"])
        raw_date = item.get("completion_date", existing["Completion_Date"])

        try:
            worker_id = validate_positive_int(raw_worker, "worker_id", required=False, allow_zero=True) or 0
            completion_status = validate_status(raw_status, "completion_status", VALID_PROGRESS_STATUSES)
            completion_date = validate_iso_date(raw_date, "completion_date", required=False)
        except ValidationError as err:
            return {
                "progress_id": progress_id,
                "status": "error",
                "error": err.message
            }

        if completion_status == "completed" and not completion_date:
            completion_date = datetime.date.today().isoformat()
        elif completion_status == "pending":
            completion_date = None

        # 3. Perform parameterized update
        cursor.execute(
            """
            UPDATE SECTION_PROGRESS
            SET Worker_ID = ?, Completion_Status = ?, Completion_Date = ?
            WHERE Progress_ID = ?;
            """,
            (worker_id, completion_status, completion_date, progress_id)
        )

        # 4. Check if all stages for the car are now completed
        cursor.execute(
            "SELECT COUNT(*) as pending_count FROM SECTION_PROGRESS WHERE Car_ID = ? AND Completion_Status != 'completed';",
            (car_id,)
        )
        pending_count = cursor.fetchone()["pending_count"]
        if pending_count == 0:
            cursor.execute("UPDATE CAR_PRODUCTION SET Status = 'completed' WHERE Car_ID = ?;", (car_id,))

        conn.commit()

        # 5. Retrieve updated record with section name
        cursor.execute(
            """
            SELECT sp.Progress_ID, sp.Car_ID, sp.Section_ID, ps.Section_Name, sp.Worker_ID, sp.Completion_Status, sp.Completion_Date
            FROM SECTION_PROGRESS sp
            JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
            WHERE sp.Progress_ID = ?;
            """,
            (progress_id,)
        )
        updated_row = row_to_dict(cursor.fetchone())

        return {
            "progress_id": progress_id,
            "status": "success",
            "data": updated_row
        }

    except Exception as exc:
        if conn:
            conn.rollback()
        return {
            "progress_id": progress_id,
            "status": "error",
            "error": str(exc)
        }
    finally:
        if conn:
            conn.close()


@api_bp.route("/section-progress/batch", methods=["POST"])
@jwt_required
@roles_required("manager", "factory_worker")
def batch_update_section_progress():
    """
    Concurrent batch update endpoint for SECTION_PROGRESS (Manager or Factory Worker).
    Uses ThreadPoolExecutor to process updates concurrently.
    """
    data = request.get_json(silent=True) or {}

    if isinstance(data, list):
        items = data
    elif isinstance(data, dict) and "updates" in data and isinstance(data["updates"], list):
        items = data["updates"]
    else:
        return jsonify({"error": "Payload must be a JSON list of update objects or an object containing an 'updates' array."}), 400

    if not items:
        return jsonify({"error": "The updates batch cannot be empty."}), 400

    max_workers = min(max(1, len(items)), 8)
    db_path = Config.DATABASE_PATH

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [executor.submit(_process_single_progress_update, item, db_path) for item in items]
        results = [f.result() for f in futures]

    successful_count = sum(1 for r in results if r.get("status") == "success")
    failed_count = sum(1 for r in results if r.get("status") == "error")

    response_data = {
        "total_received": len(items),
        "successful_count": successful_count,
        "failed_count": failed_count,
        "results": results
    }

    if failed_count > 0 and successful_count > 0:
        status_code = 207
    elif failed_count > 0 and successful_count == 0:
        status_code = 400
    else:
        status_code = 200

    return jsonify(response_data), status_code
