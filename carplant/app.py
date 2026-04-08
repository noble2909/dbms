
from flask import (
    Flask, render_template, request, redirect,
    url_for, session, flash, g
)
from functools import wraps
import pymysql
import pymysql.cursors
from config import Config

app = Flask(__name__)
app.config.from_object(Config)

# ──────────────────────────────────────────────
# DB helpers
# ──────────────────────────────────────────────
def _new_connection():
    return pymysql.connect(
        host=Config.DB_HOST,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        database=Config.DB_NAME,
        port=Config.DB_PORT,
        charset="utf8mb4",
        autocommit=False,
        cursorclass=pymysql.cursors.DictCursor,
    )

def get_db():
    if "db" not in g:
        g.db = _new_connection()
    else:
        # Reconnect if the server closed the connection
        try:
            g.db.ping(reconnect=True)
        except pymysql.Error:
            g.db = _new_connection()
    return g.db

@app.teardown_appcontext
def close_db(error):
    db = g.pop("db", None)
    if db is not None:
        db.close()

def query_db(sql, args=(), one=False):
    cur = get_db().cursor()
    try:
        cur.execute(sql, args)
        rv = cur.fetchall()
        return (rv[0] if rv else None) if one else rv
    finally:
        cur.close()

def execute_db(sql, args=()):
    conn = get_db()
    cur = conn.cursor()
    try:
        cur.execute(sql, args)
        conn.commit()
        return cur.lastrowid
    except pymysql.Error:
        conn.rollback()
        raise
    finally:
        cur.close()


# ──────────────────────────────────────────────
# Auth decorators
# ──────────────────────────────────────────────
def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("login"))
        return f(*args, **kwargs)
    return decorated

def role_required(*allowed_roles):
    def decorator(f):
        @wraps(f)
        def decorated(*args, **kwargs):
            if "user_id" not in session:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("login"))
            if session.get("role") not in allowed_roles:
                flash("You do not have permission to access that page.", "danger")
                return redirect(url_for("login"))
            return f(*args, **kwargs)
        return decorated
    return decorator


# ──────────────────────────────────────────────
# Root
# ──────────────────────────────────────────────
@app.route("/")
def index():
    if "user_id" not in session:
        return redirect(url_for("login"))
    role = session.get("role")
    if role == "salesperson":
        return redirect(url_for("salesperson_dashboard"))
    if role == "factory_worker":
        return redirect(url_for("factory_dashboard"))
    if role == "manager":
        return redirect(url_for("manager_dashboard"))
    return redirect(url_for("login"))


# ──────────────────────────────────────────────
# Auth
# ──────────────────────────────────────────────
@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("index"))

    if request.method == "POST":
        email    = request.form.get("email", "").strip()
        password = request.form.get("password", "").strip()

        user = query_db(
            "SELECT * FROM USER WHERE Email = %s AND Password = %s",
            (email, password),
            one=True,
        )
        if user:
            session["user_id"]       = user["User_ID"]
            session["user_name"]     = user["Name"]
            session["role"]          = user["Role"]
            session["dealership_id"] = user.get("Dealership_ID")
            
            flash(f"Welcome back, {user['Name']}!", "success")
            
            # Redirect explicitly based on role
            if user["Role"] == "salesperson":
                return redirect(url_for("salesperson_dashboard"))
            elif user["Role"] == "factory_worker":
                return redirect(url_for("factory_dashboard"))
            elif user["Role"] == "manager":
                return redirect(url_for("manager_dashboard"))
            else:
                return redirect(url_for("index"))
        else:
            flash("Invalid email or password.", "danger")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


# ──────────────────────────────────────────────
# Salesperson routes
# ──────────────────────────────────────────────
@app.route("/salesperson/dashboard")
@role_required("salesperson", "manager")
def salesperson_dashboard():
    user_id = session["user_id"]
    is_manager = session.get("role") == "manager"

    if is_manager:
        total_orders = query_db("SELECT COUNT(*) AS cnt FROM ORDER_TABLE", one=True)["cnt"]
        pending = query_db("SELECT COUNT(*) AS cnt FROM ORDER_TABLE WHERE Status = 'pending'", one=True)["cnt"]
        delivered = query_db("SELECT COUNT(*) AS cnt FROM ORDER_TABLE WHERE Status = 'delivered'", one=True)["cnt"]
        recent_orders = query_db(
            """
            SELECT o.Order_ID, c.Name AS customer_name,
                   v.Variant_Name, o.Order_Date, o.Status
            FROM ORDER_TABLE o
            JOIN CUSTOMER c ON o.Customer_ID = c.Customer_ID
            JOIN VARIANT  v ON o.Variant_ID  = v.Variant_ID
            ORDER BY o.Order_Date DESC
            LIMIT 5
            """
        )
    else:
        total_orders = query_db(
            "SELECT COUNT(*) AS cnt FROM ORDER_TABLE WHERE Salesperson_ID = %s",
            (user_id,), one=True
        )["cnt"]
        pending = query_db(
            "SELECT COUNT(*) AS cnt FROM ORDER_TABLE WHERE Salesperson_ID = %s AND Status = 'pending'",
            (user_id,), one=True
        )["cnt"]
        delivered = query_db(
            "SELECT COUNT(*) AS cnt FROM ORDER_TABLE WHERE Salesperson_ID = %s AND Status = 'delivered'",
            (user_id,), one=True
        )["cnt"]
        recent_orders = query_db(
            """
            SELECT o.Order_ID, c.Name AS customer_name,
                   v.Variant_Name, o.Order_Date, o.Status
            FROM ORDER_TABLE o
            JOIN CUSTOMER c ON o.Customer_ID = c.Customer_ID
            JOIN VARIANT  v ON o.Variant_ID  = v.Variant_ID
            WHERE o.Salesperson_ID = %s
            ORDER BY o.Order_Date DESC
            LIMIT 5
            """,
            (user_id,)
        )

    return render_template(
        "salesperson/dashboard.html",
        total_orders=total_orders,
        pending=pending,
        delivered=delivered,
        recent_orders=recent_orders,
    )


@app.route("/salesperson/orders")
@role_required("salesperson", "manager")
def salesperson_orders():
    user_id = session["user_id"]
    is_manager = session.get("role") == "manager"
    status_filter = request.args.get("status", "")

    query = """
        SELECT o.Order_ID, c.Name AS customer_name,
               m.Model_Name, v.Variant_Name, o.Order_Date, o.Status,
               CASE
                 WHEN o.Status IN ('completed', 'delivered') THEN 'Production Complete'
                 WHEN cp.Status = 'completed' THEN 'Production Complete'
                 ELSE COALESCE(
                   (SELECT ps.Section_Name
                    FROM SECTION_PROGRESS sp
                    JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
                    WHERE sp.Car_ID = cp.Car_ID AND sp.Completion_Status = 'pending'
                    ORDER BY sp.Section_ID ASC LIMIT 1),
                   'Not Started'
                 )
               END AS Production_Status
        FROM ORDER_TABLE o
        JOIN CUSTOMER c ON o.Customer_ID = c.Customer_ID
        JOIN VARIANT  v ON o.Variant_ID  = v.Variant_ID
        JOIN MODEL    m ON v.Model_ID    = m.Model_ID
        LEFT JOIN CAR_PRODUCTION cp ON o.Order_ID = cp.Order_ID
        WHERE 1=1
    """

    args = []
    if not is_manager:
        query += " AND o.Salesperson_ID = %s"
        args.append(user_id)
    if status_filter:
        query += " AND o.Status = %s"
        args.append(status_filter)

    query += " ORDER BY o.Order_Date DESC"

    orders = query_db(query, tuple(args))
    return render_template("salesperson/track_orders.html", orders=orders, current_status=status_filter)


@app.route("/salesperson/new-order", methods=["GET", "POST"])
@role_required("salesperson", "manager")
def salesperson_new_order():
    user_id      = session["user_id"]
    dealership_id = session.get("dealership_id")

    customers = query_db(
        "SELECT Customer_ID, Name FROM CUSTOMER WHERE Dealership_ID = %s",
        (dealership_id,)
    )
    models = query_db("SELECT Model_ID, Model_Name FROM MODEL ORDER BY Model_Name")
    
    variants = query_db(
        """
        SELECT Variant_ID, Model_ID, Variant_Name, Cost
        FROM VARIANT
        ORDER BY Variant_Name
        """
    )

    if request.method == "POST":
        customer_id = request.form.get("customer_id")
        variant_id  = request.form.get("variant_id")
        order_date  = request.form.get("order_date")

        if not all([customer_id, variant_id, order_date]):
            flash("All fields are required.", "danger")
        else:
            execute_db(
                """
                INSERT INTO ORDER_TABLE (Customer_ID, Variant_ID, Salesperson_ID, Order_Date, Status)
                VALUES (%s, %s, %s, %s, 'pending')
                """,
                (customer_id, variant_id, user_id, order_date)
            )
            flash("Order placed successfully!", "success")
            return redirect(url_for("salesperson_orders"))

    return render_template(
        "salesperson/new_order.html",
        customers=customers,
        models=models,
        variants=variants,
    )


@app.route("/salesperson/customers", methods=["GET", "POST"])
@role_required("salesperson", "manager")
def salesperson_customers():
    dealership_id = session.get("dealership_id")
    is_manager = session.get("role") == "manager"

    if request.method == "POST":
        name = request.form.get("name")
        phone = request.form.get("phone")
        email = request.form.get("email")
        address = request.form.get("address")
        post_dealership = request.form.get("dealership_id") if is_manager else dealership_id

        if all([name, phone, email, address, post_dealership]):
            try:
                execute_db(
                    """
                    INSERT INTO CUSTOMER (Name, Phone, Email, Address, Dealership_ID)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (name, phone, email, address, post_dealership)
                )
                flash("New customer added successfully!", "success")
            except pymysql.Error as err:
                flash(f"Error adding customer: {err}", "danger")
        else:
            flash("All fields are required.", "danger")
        return redirect(url_for("salesperson_customers"))

    if is_manager:
        customers = query_db(
            """
            SELECT c.Customer_ID, c.Name, c.Phone, c.Email, c.Address,
                   COUNT(o.Order_ID) AS order_count
            FROM CUSTOMER c
            LEFT JOIN ORDER_TABLE o ON c.Customer_ID = o.Customer_ID
            GROUP BY c.Customer_ID
            ORDER BY c.Name
            """
        )
    else:
        customers = query_db(
            """
            SELECT c.Customer_ID, c.Name, c.Phone, c.Email, c.Address,
                   COUNT(o.Order_ID) AS order_count
            FROM CUSTOMER c
            LEFT JOIN ORDER_TABLE o ON c.Customer_ID = o.Customer_ID
            WHERE c.Dealership_ID = %s
            GROUP BY c.Customer_ID
            ORDER BY c.Name
            """,
            (dealership_id,)
        )

    dealerships = query_db("SELECT Dealership_ID, Name FROM DEALERSHIP ORDER BY Name") if is_manager else []
    return render_template("salesperson/customers.html", customers=customers, dealerships=dealerships, is_manager=is_manager)


@app.route("/salesperson/variants")
@role_required("salesperson", "manager")
def salesperson_variants():
    variants = query_db(
        """
        SELECT v.Variant_ID, m.Model_Name, m.Manufacturer, m.Launch_Year,
               v.Variant_Name, v.Engine_Type, v.Fuel_Type, v.Transmission, v.Cost
        FROM VARIANT v
        JOIN MODEL m ON v.Model_ID = m.Model_ID
        ORDER BY m.Model_Name, v.Variant_Name
        """
    )
    return render_template("salesperson/variants.html", variants=variants)


# ──────────────────────────────────────────────
# Factory Worker routes
# ──────────────────────────────────────────────
@app.route("/factory/dashboard")
@role_required("factory_worker", "manager")
def factory_dashboard():
    worker_id = session["user_id"]

    section_info = query_db(
        """
        SELECT ps.Section_Name 
        FROM SECTION_PROGRESS sp
        JOIN PRODUCTION_SECTION ps ON sp.Section_ID = ps.Section_ID
        WHERE sp.Worker_ID = %s LIMIT 1
        """, (worker_id,), one=True
    )
    section_name = section_info["Section_Name"] if section_info else "Unassigned Section"

    pending_tasks = query_db(
        """
        SELECT sp.Progress_ID, cp.Car_ID, cp.Order_ID, 
               m.Model_Name, v.Variant_Name, cp.Production_Start_Date
        FROM SECTION_PROGRESS sp
        JOIN CAR_PRODUCTION cp ON sp.Car_ID = cp.Car_ID
        JOIN VARIANT v ON cp.Variant_ID = v.Variant_ID
        JOIN MODEL m ON v.Model_ID = m.Model_ID
        WHERE sp.Worker_ID = %s AND sp.Completion_Status = 'pending'
        ORDER BY cp.Production_Start_Date ASC
        """, (worker_id,)
    )

    completed_tasks = query_db(
        """
        SELECT cp.Car_ID, m.Model_Name, v.Variant_Name, sp.Completion_Date
        FROM SECTION_PROGRESS sp
        JOIN CAR_PRODUCTION cp ON sp.Car_ID = cp.Car_ID
        JOIN VARIANT v ON cp.Variant_ID = v.Variant_ID
        JOIN MODEL m ON v.Model_ID = m.Model_ID
        WHERE sp.Worker_ID = %s AND sp.Completion_Status = 'completed'
        ORDER BY sp.Completion_Date DESC
        """, (worker_id,)
    )

    return render_template(
        "factory_worker/dashboard.html",
        section_name=section_name,
        pending_tasks=pending_tasks,
        completed_tasks=completed_tasks,
    )


@app.route("/factory/complete-section", methods=["POST"])
@role_required("factory_worker", "manager")
def factory_complete_section():
    worker_id = session["user_id"]
    progress_id = request.form.get("progress_id")
    
    if progress_id:
        execute_db(
            """
            UPDATE SECTION_PROGRESS 
            SET Completion_Status = 'completed', Completion_Date = CURDATE()
            WHERE Progress_ID = %s AND Worker_ID = %s
            """, (progress_id, worker_id)
        )
        
        prog = query_db("SELECT Car_ID FROM SECTION_PROGRESS WHERE Progress_ID = %s", (progress_id,), one=True)
        if prog:
            car_id = prog["Car_ID"]
            pending = query_db(
                "SELECT COUNT(*) AS cnt FROM SECTION_PROGRESS WHERE Car_ID = %s AND Completion_Status != 'completed'",
                (car_id,), one=True
            )["cnt"]
            
            if pending == 0:
                issues = query_db(
                    "SELECT COUNT(*) AS cnt FROM ISSUE_LOG WHERE Car_ID = %s AND Status = 'open'",
                    (car_id,), one=True
                )["cnt"]

                if issues > 0:
                    flash(f"Section complete! However, Car #{car_id} is held in QC due to {issues} open issue(s).", "warning")
                else:
                    execute_db(
                        "INSERT INTO PRODUCED_CAR (Car_ID, Completion_Date, Quality_Status) VALUES (%s, CURDATE(), 'passed') "
                        "ON DUPLICATE KEY UPDATE Completion_Date=CURDATE()", (car_id,)
                    )
                    execute_db("UPDATE CAR_PRODUCTION SET Status = 'completed' WHERE Car_ID = %s", (car_id,))
                    
                    cp = query_db("SELECT Order_ID FROM CAR_PRODUCTION WHERE Car_ID = %s", (car_id,), one=True)
                    if cp:
                        execute_db("UPDATE ORDER_TABLE SET Status = 'completed' WHERE Order_ID = %s", (cp["Order_ID"],))
                    
                    flash("Section complete! The car has successfully finished all production phases.", "success")
            else:
                flash("Section marked as complete.", "success")

    return redirect(url_for("factory_dashboard"))


# ──────────────────────────────────────────────
# Quality Control routes
# ──────────────────────────────────────────────
@app.route("/qc")
def qc_dashboard():
    role = session.get("role")
    if role not in ["manager", "factory_worker"]:
        flash("Unauthorized access.", "danger")
        return redirect(url_for("login"))

    open_issues = query_db(
        """
        SELECT i.Issue_ID, i.Car_ID, i.Description, i.Created_At,
               u.Name AS Reporter_Name, m.Model_Name, v.Variant_Name
        FROM ISSUE_LOG i
        JOIN CAR_PRODUCTION cp ON i.Car_ID = cp.Car_ID
        JOIN VARIANT v ON cp.Variant_ID = v.Variant_ID
        JOIN MODEL m ON v.Model_ID = m.Model_ID
        JOIN USER u ON i.Reporter_ID = u.User_ID
        WHERE i.Status = 'open'
        ORDER BY i.Created_At DESC
        """
    )
    
    resolved_issues = query_db(
        """
        SELECT i.Issue_ID, i.Car_ID, i.Description, i.Resolved_At,
               u.Name AS Reporter_Name, m.Model_Name, v.Variant_Name
        FROM ISSUE_LOG i
        JOIN CAR_PRODUCTION cp ON i.Car_ID = cp.Car_ID
        JOIN VARIANT v ON cp.Variant_ID = v.Variant_ID
        JOIN MODEL m ON v.Model_ID = m.Model_ID
        JOIN USER u ON i.Reporter_ID = u.User_ID
        WHERE i.Status = 'resolved'
        ORDER BY i.Resolved_At DESC
        """
    )

    return render_template("qc/dashboard.html", open_issues=open_issues, resolved_issues=resolved_issues)


@app.route("/qc/raise", methods=["POST"])
def qc_raise():
    role = session.get("role")
    if role not in ["manager", "factory_worker"]:
        return redirect(url_for("login"))
        
    car_id = request.form.get("car_id")
    description = request.form.get("description")
    reporter_id = session.get("user_id")
    
    if car_id and description:
        execute_db(
            "INSERT INTO ISSUE_LOG (Car_ID, Reporter_ID, Description, Status) VALUES (%s, %s, %s, 'open')",
            (car_id, reporter_id, description)
        )
        flash(f"QC Issue logged for Car #{car_id}.", "danger")
        
    return redirect(request.referrer or url_for("qc_dashboard"))


@app.route("/qc/resolve", methods=["POST"])
def qc_resolve():
    role = session.get("role")
    if role not in ["manager", "factory_worker"]:
        return redirect(url_for("login"))
        
    issue_id = request.form.get("issue_id")
    
    if issue_id:
        execute_db(
            "UPDATE ISSUE_LOG SET Status = 'resolved', Resolved_At = CURRENT_TIMESTAMP WHERE Issue_ID = %s",
            (issue_id,)
        )
        
        i = query_db("SELECT Car_ID FROM ISSUE_LOG WHERE Issue_ID = %s", (issue_id,), one=True)
        if i:
            car_id = i["Car_ID"]
            pending_sections = query_db(
                "SELECT COUNT(*) AS cnt FROM SECTION_PROGRESS WHERE Car_ID = %s AND Completion_Status != 'completed'",
                (car_id,), one=True
            )["cnt"]
            open_issues = query_db(
                "SELECT COUNT(*) AS cnt FROM ISSUE_LOG WHERE Car_ID = %s AND Status = 'open'",
                (car_id,), one=True
            )["cnt"]
            
            if pending_sections == 0 and open_issues == 0:
                execute_db(
                    "INSERT INTO PRODUCED_CAR (Car_ID, Completion_Date, Quality_Status) VALUES (%s, CURDATE(), 'passed') "
                    "ON DUPLICATE KEY UPDATE Completion_Date=CURDATE()", (car_id,)
                )
                execute_db("UPDATE CAR_PRODUCTION SET Status = 'completed' WHERE Car_ID = %s", (car_id,))
                
                cp = query_db("SELECT Order_ID FROM CAR_PRODUCTION WHERE Car_ID = %s", (car_id,), one=True)
                if cp:
                    execute_db("UPDATE ORDER_TABLE SET Status = 'completed' WHERE Order_ID = %s", (cp["Order_ID"],))
                
                flash(f"Issue #{issue_id} resolved! Car #{car_id} was fully built and has now been released to Completed Cars.", "success")
            else:
                flash(f"Issue #{issue_id} resolved successfully.", "success")

    return redirect(url_for("qc_dashboard"))


# ──────────────────────────────────────────────
# Manager routes
# ──────────────────────────────────────────────
@app.route("/manager/dashboard")
@role_required("manager")
def manager_dashboard():
    # 1. Overview Stats
    total_orders = query_db("SELECT COUNT(*) AS cnt FROM ORDER_TABLE", one=True)["cnt"]
    in_prod      = query_db("SELECT COUNT(*) AS cnt FROM CAR_PRODUCTION WHERE Status = 'in_production'", one=True)["cnt"]
    completed    = query_db("SELECT COUNT(*) AS cnt FROM PRODUCED_CAR", one=True)["cnt"]
    total_dealerships = query_db("SELECT COUNT(*) AS cnt FROM DEALERSHIP", one=True)["cnt"]

    # 2. Charts
    orders_per_dealership = query_db(
        """
        SELECT d.Name AS label, COUNT(o.Order_ID) AS count
        FROM DEALERSHIP d
        LEFT JOIN CUSTOMER c ON d.Dealership_ID = c.Dealership_ID
        LEFT JOIN ORDER_TABLE o ON c.Customer_ID = o.Customer_ID
        GROUP BY d.Dealership_ID
        ORDER BY count DESC
        """
    )
    order_status_dist = query_db("SELECT Status AS label, COUNT(*) AS count FROM ORDER_TABLE GROUP BY Status")

    # 3. All Orders
    dealership_id_filter = request.args.get("dealership_id", "")
    status_filter = request.args.get("status", "")

    query = """
        SELECT o.Order_ID, c.Name AS customer_name, d.Name AS dealership_name,
               m.Model_Name, v.Variant_Name, o.Order_Date, o.Status
        FROM ORDER_TABLE o
        JOIN CUSTOMER c ON o.Customer_ID = c.Customer_ID
        JOIN DEALERSHIP d ON c.Dealership_ID = d.Dealership_ID
        JOIN VARIANT v ON o.Variant_ID = v.Variant_ID
        JOIN MODEL m ON v.Model_ID = m.Model_ID
        WHERE 1=1
    """
    args = []
    if dealership_id_filter:
        query += " AND d.Dealership_ID = %s"
        args.append(dealership_id_filter)
    if status_filter:
        query += " AND o.Status = %s"
        args.append(status_filter)
    query += " ORDER BY o.Order_Date DESC"
    all_orders = query_db(query, tuple(args))
    dealerships = query_db("SELECT Dealership_ID, Name FROM DEALERSHIP ORDER BY Name")

    # 4. Production Status
    production_cars = query_db(
        """
        SELECT cp.Car_ID, cp.Order_ID, m.Model_Name, v.Variant_Name, cp.Production_Start_Date,
               (SELECT COUNT(*) FROM SECTION_PROGRESS sp WHERE sp.Car_ID = cp.Car_ID AND sp.Completion_Status = 'completed') AS sections_completed,
               COALESCE(
                 (SELECT ps.Section_Name 
                  FROM SECTION_PROGRESS sp2 
                  JOIN PRODUCTION_SECTION ps ON sp2.Section_ID = ps.Section_ID 
                  WHERE sp2.Car_ID = cp.Car_ID AND sp2.Completion_Status = 'pending' 
                  ORDER BY sp2.Section_ID ASC LIMIT 1), 
                 'Completed'
               ) AS Current_Section
        FROM CAR_PRODUCTION cp
        JOIN VARIANT v ON cp.Variant_ID = v.Variant_ID
        JOIN MODEL m ON v.Model_ID = m.Model_ID
        WHERE cp.Status = 'in_production'
        ORDER BY cp.Production_Start_Date ASC
        """
    )

    # 5. Completed Cars
    completed_cars = query_db(
        """
        SELECT pc.Produced_Car_ID, pc.Car_ID, m.Model_Name, v.Variant_Name, 
               d.Name AS dealership_name, pc.Completion_Date, pc.Quality_Status
        FROM PRODUCED_CAR pc
        JOIN CAR_PRODUCTION cp ON pc.Car_ID = cp.Car_ID
        JOIN ORDER_TABLE o ON cp.Order_ID = o.Order_ID
        JOIN CUSTOMER c ON o.Customer_ID = c.Customer_ID
        JOIN DEALERSHIP d ON c.Dealership_ID = d.Dealership_ID
        JOIN VARIANT v ON cp.Variant_ID = v.Variant_ID
        JOIN MODEL m ON v.Model_ID = m.Model_ID
        ORDER BY pc.Completion_Date DESC
        """
    )

    return render_template(
        "manager/dashboard.html",
        total_orders=total_orders,
        in_prod=in_prod,
        completed=completed,
        total_dealerships=total_dealerships,
        orders_per_dealership=orders_per_dealership,
        order_status_dist=order_status_dist,
        all_orders=all_orders,
        dealerships=dealerships,
        current_dealership=dealership_id_filter,
        current_status=status_filter,
        production_cars=production_cars,
        completed_cars=completed_cars
    )


@app.route("/manager/accept-order", methods=["POST"])
@role_required("manager")
def manager_accept_order():
    order_id = request.form.get("order_id")
    if not order_id:
        return redirect(url_for("manager_dashboard"))

    o = query_db("SELECT Variant_ID, Status FROM ORDER_TABLE WHERE Order_ID = %s", (order_id,), one=True)
    if not o or o["Status"] != 'pending':
        flash("Order cannot be accepted. It might have already been processed.", "warning")
        return redirect(url_for("manager_dashboard"))
        
    # Start production immediately
    car_id = execute_db(
        "INSERT INTO CAR_PRODUCTION (Order_ID, Variant_ID, Production_Start_Date, Status) VALUES (%s, %s, CURDATE(), 'in_production')",
        (order_id, o["Variant_ID"])
    )
    
    # Assign sections to available workers uniformly to distribute load
    workers = query_db("SELECT User_ID FROM USER WHERE Role = 'factory_worker' LIMIT 6")
    worker_ids = [w["User_ID"] for w in workers]
    if not worker_ids:
        worker_ids = [session["user_id"]]
        
    for section_id in range(1, 7):
        w_id = worker_ids[section_id % len(worker_ids)]
        execute_db(
            "INSERT INTO SECTION_PROGRESS (Car_ID, Section_ID, Worker_ID, Completion_Status) VALUES (%s, %s, %s, 'pending')",
            (car_id, section_id, w_id)
        )
        
    # Order is now in production
    execute_db("UPDATE ORDER_TABLE SET Status = 'in_production' WHERE Order_ID = %s", (order_id,))
    
    flash(f"Order #{order_id} explicitly accepted! Pipeline generated for Car #{car_id}.", "success")
    return redirect(url_for("manager_dashboard"))

# ──────────────────────────────────────────────
# Run
# ──────────────────────────────────────────────
if __name__ == "__main__":
    app.run(debug=True)
