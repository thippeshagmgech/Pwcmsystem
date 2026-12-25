import os
import uuid
from functools import wraps

from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from flask import Flask, render_template, request, redirect, url_for, session, flash

from database import get_db_connection, create_tables, create_reward_table

app = Flask(__name__)
app.secret_key = "temporary-development-key"

# IMAGE UPLOAD CONFIGURATION
app.config["UPLOAD_FOLDER"] = os.path.join(app.root_path, "static", "uploads")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024
os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)


# LOGIN REQUIRED DECORATOR
def login_required(role=None):
    def decorator(function):
        @wraps(function)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                flash("Please login first.", "warning")
                return redirect(url_for("login"))

            if role and session.get("role") != role:
                flash("Access denied! You are not authorized.", "danger")
                return redirect(url_for("login"))

            return function(*args, **kwargs)

        return wrapper

    return decorator


# ==========================================
# REWARD HELPER FUNCTION (+10 POINTS ONCE PER RESOLVED COMPLAINT)
# ==========================================
def award_citizen_reward(connection, complaint_id, citizen_id):
    cursor = connection.execute("""
        INSERT OR IGNORE INTO reward_transactions
        (citizen_id, complaint_id, points, description)
        VALUES (?, ?, 10, ?)
    """, (
        citizen_id,
        complaint_id,
        "Reward for successfully resolved waste complaint"
    ))
    return cursor.rowcount == 1


# HOME PAGE
@app.route("/")
def home():
    return render_template("index.html")


# LOGIN PAGE
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Please enter email and password.", "danger")
            return redirect(url_for("login"))

        connection = get_db_connection()

        try:
            user = connection.execute(
                """
                SELECT * FROM users
                WHERE email = ? AND status = 'Active'
                """,
                (email,),
            ).fetchone()

            if user and check_password_hash(user["password"], password):
                session["user_id"] = user["id"]
                session["name"] = user["name"]
                session["email"] = user["email"]
                session["role"] = user["role"]

                flash("Login successful!", "success")

                if user["role"] == "admin":
                    return redirect(url_for("admin_dashboard"))
                elif user["role"] == "citizen":
                    return redirect(url_for("citizen_dashboard"))
                elif user["role"] == "worker":
                    return redirect(url_for("worker_dashboard"))
            else:
                flash("Invalid email or password.", "danger")

        finally:
            connection.close()

        return redirect(url_for("login"))

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been logged out successfully.", "success")
    return redirect(url_for("login"))


# REGISTRATION PAGE
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        role = request.form.get("role", "").strip().lower()

        if not all([name, email, phone, password, confirm_password, role]):
            flash("Please fill all fields.", "danger")
            return redirect(url_for("register"))

        if role not in ["citizen", "worker"]:
            flash("Invalid registration role.", "danger")
            return redirect(url_for("register"))

        if not phone.isdigit() or len(phone) != 10:
            flash("Enter a valid 10-digit phone number.", "danger")
            return redirect(url_for("register"))

        if len(password) < 8:
            flash("Password must contain at least 8 characters.", "danger")
            return redirect(url_for("register"))

        if password != confirm_password:
            flash("Passwords do not match.", "danger")
            return redirect(url_for("register"))

        connection = get_db_connection()

        try:
            existing_user = connection.execute(
                "SELECT id FROM users WHERE email = ?", (email,)
            ).fetchone()

            if existing_user:
                flash("Email address is already registered.", "danger")
                return redirect(url_for("register"))

            hashed_password = generate_password_hash(password)

            cursor = connection.execute(
                """
                INSERT INTO users (name, email, phone, password, role)
                VALUES (?, ?, ?, ?, ?)
                """,
                (name, email, phone, hashed_password, role),
            )

            user_id = cursor.lastrowid

            if role == "worker":
                connection.execute(
                    """
                    INSERT INTO workers (user_id, assigned_area)
                    VALUES (?, ?)
                    """,
                    (user_id, "Not Assigned"),
                )

            connection.commit()
            flash("Registration successful! Please login.", "success")
            return redirect(url_for("login"))

        except Exception as error:
            connection.rollback()
            print("Registration Error:", error)
            flash("Registration failed. Please try again.", "danger")

        finally:
            connection.close()

    return render_template("register.html")


# ==========================================
# ADMIN ROUTES
# ==========================================
@app.route("/admin/dashboard")
@login_required("admin")
def admin_dashboard():
    connection = get_db_connection()

    try:
        total_citizens = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'citizen'"
        ).fetchone()[0]

        total_workers = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'worker'"
        ).fetchone()[0]

        total_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints"
        ).fetchone()[0]

        pending_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Pending'"
        ).fetchone()[0]

        assigned_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Assigned'"
        ).fetchone()[0]

        in_progress_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'In Progress'"
        ).fetchone()[0]

        resolved_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Resolved'"
        ).fetchone()[0]

        today_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE date(created_at) = date('now', 'localtime')"
        ).fetchone()[0]

        recent_complaints = connection.execute("""
            SELECT
                complaints.id,
                complaints.title,
                complaints.category,
                complaints.location,
                complaints.status,
                complaints.created_at,
                users.name AS citizen_name
            FROM complaints
            JOIN users ON complaints.citizen_id = users.id
            ORDER BY complaints.created_at DESC
            LIMIT 5
        """).fetchall()

    finally:
        connection.close()

    return render_template(
        "admin/dashboard.html",
        total_citizens=total_citizens,
        total_workers=total_workers,
        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        assigned_complaints=assigned_complaints,
        in_progress_complaints=in_progress_complaints,
        resolved_complaints=resolved_complaints,
        today_complaints=today_complaints,
        recent_complaints=recent_complaints,
    )


# ==========================================
# ADMIN MANAGE COMPLAINTS
# ==========================================
@app.route("/admin/complaints")
@login_required("admin")
def admin_complaints():
    connection = get_db_connection()

    try:
        complaints = connection.execute("""
            SELECT
                c.*,
                u.name AS citizen_name,
                u.phone AS citizen_phone,
                (
                    SELECT worker_user.name
                    FROM assignments a
                    JOIN workers w ON a.worker_id = w.id
                    JOIN users worker_user ON w.user_id = worker_user.id
                    WHERE a.complaint_id = c.id
                    ORDER BY a.assigned_at DESC
                    LIMIT 1
                ) AS assigned_worker
            FROM complaints c
            JOIN users u ON c.citizen_id = u.id
            ORDER BY c.created_at DESC
        """).fetchall()

        workers = connection.execute("""
            SELECT
                w.id,
                u.name,
                w.assigned_area
            FROM workers w
            JOIN users u ON w.user_id = u.id
            WHERE u.status = 'Active'
            ORDER BY u.name
        """).fetchall()

        total = len(complaints)
        pending = sum(1 for c in complaints if c["status"] == "Pending")
        in_progress = sum(1 for c in complaints if c["status"] == "In Progress")
        resolved = sum(1 for c in complaints if c["status"] == "Resolved")

    finally:
        connection.close()

    return render_template(
        "admin/complaints.html",
        complaints=complaints,
        workers=workers,
        total=total,
        pending=pending,
        in_progress=in_progress,
        resolved=resolved,
    )


# =====================================================
# 1. ADMIN COMPLAINT UPDATE WITH CITIZEN NOTIFICATION & REWARD
# =====================================================
@app.route("/admin/complaints/update", methods=["POST"])
@login_required("admin")
def update_complaint():
    complaint_id = request.form.get("complaint_id", type=int)
    worker_id = request.form.get("worker_id", type=int)
    status = request.form.get("status", "").strip()

    allowed_statuses = ["Pending", "Assigned", "In Progress", "Resolved"]

    if not complaint_id or status not in allowed_statuses:
        flash("Invalid complaint details.", "danger")
        return redirect(url_for("admin_complaints"))

    connection = get_db_connection()

    try:
        complaint = connection.execute("""
            SELECT id, citizen_id, title, status
            FROM complaints
            WHERE id = ?
        """, (complaint_id,)).fetchone()

        if not complaint:
            flash("Complaint not found.", "danger")
            return redirect(url_for("admin_complaints"))

        old_status = complaint["status"]

        assignment = connection.execute("""
            SELECT id, worker_id
            FROM assignments
            WHERE complaint_id = ?
            ORDER BY assigned_at DESC, id DESC
            LIMIT 1
        """, (complaint_id,)).fetchone()

        old_worker_id = assignment["worker_id"] if assignment else None

        if worker_id is not None:
            worker = connection.execute("""
                SELECT w.id
                FROM workers w
                JOIN users u ON u.id = w.user_id
                WHERE w.id = ? AND u.status = 'Active'
            """, (worker_id,)).fetchone()

            if not worker:
                flash("Selected worker is invalid or inactive.", "danger")
                return redirect(url_for("admin_complaints"))

        if status in ["Assigned", "In Progress", "Resolved"]:
            if worker_id is None:
                worker_id = old_worker_id

            if worker_id is None:
                flash("Please select a worker.", "warning")
                return redirect(url_for("admin_complaints"))

            assignment_status = (
                "Completed" if status == "Resolved" else status
            )

            if assignment:
                connection.execute("""
                    UPDATE assignments
                    SET worker_id = ?,
                        status = ?,
                        completed_at = CASE
                            WHEN ? = 'Completed'
                            THEN CURRENT_TIMESTAMP
                            ELSE NULL
                        END
                    WHERE id = ?
                """, (
                    worker_id,
                    assignment_status,
                    assignment_status,
                    assignment["id"]
                ))
            else:
                connection.execute("""
                    INSERT INTO assignments (
                        complaint_id,
                        worker_id,
                        assigned_by,
                        status,
                        completed_at
                    )
                    VALUES (?, ?, ?, ?, CASE
                        WHEN ? = 'Completed'
                        THEN CURRENT_TIMESTAMP
                        ELSE NULL
                    END)
                """, (
                    complaint_id,
                    worker_id,
                    session["user_id"],
                    assignment_status,
                    assignment_status
                ))

        elif assignment:
            connection.execute("""
                DELETE FROM assignments
                WHERE id = ?
            """, (assignment["id"],))

        connection.execute("""
            UPDATE complaints
            SET status = ?
            WHERE id = ?
        """, (status, complaint_id))

        reward_added = False
        if status == "Resolved":
            reward_added = award_citizen_reward(
                connection,
                complaint_id,
                complaint["citizen_id"]
            )

        status_changed = old_status != status
        worker_changed = (
            worker_id is not None and old_worker_id != worker_id
        )

        if status_changed or worker_changed:
            if status == "Pending":
                message = (
                    f"Your complaint '{complaint['title']}' "
                    "is now Pending."
                )
            elif status == "Assigned":
                message = (
                    f"Your complaint '{complaint['title']}' "
                    "has been assigned to a collection worker."
                )
            elif status == "In Progress":
                message = (
                    f"Collection work for '{complaint['title']}' "
                    "is now in progress."
                )
            else:
                if reward_added:
                    message = (
                        f"Your complaint '{complaint['title']}' "
                        "has been resolved successfully. You earned +10 reward points!"
                    )
                else:
                    message = (
                        f"Your complaint '{complaint['title']}' "
                        "has been resolved successfully."
                    )

            connection.execute("""
                INSERT INTO notifications (
                    user_id,
                    complaint_id,
                    message,
                    is_read
                )
                VALUES (?, ?, ?, 0)
            """, (
                complaint["citizen_id"],
                complaint_id,
                message
            ))

        connection.commit()
        flash("Complaint updated successfully!", "success")

    except Exception as error:
        connection.rollback()
        print("Complaint Update Error:", error)
        flash("Unable to update complaint.", "danger")

    finally:
        connection.close()

    return redirect(url_for("admin_complaints"))


# ==========================================
# ADMIN WORKERS MANAGEMENT
# ==========================================
@app.route("/admin/workers")
@login_required("admin")
def admin_workers():
    connection = get_db_connection()

    try:
        workers = connection.execute("""
            SELECT
                w.id AS worker_id,
                u.id AS user_id,
                u.name,
                u.email,
                u.phone,
                u.status,
                w.assigned_area,
                w.availability,
                COUNT(a.id) AS total_tasks,
                SUM(CASE WHEN a.status = 'Completed' THEN 1 ELSE 0 END) AS completed_tasks,
                SUM(CASE WHEN a.status IN ('Assigned', 'In Progress') THEN 1 ELSE 0 END) AS active_tasks
            FROM workers w
            JOIN users u ON w.user_id = u.id
            LEFT JOIN assignments a ON w.id = a.worker_id
            WHERE u.role = 'worker'
            GROUP BY w.id, u.id
            ORDER BY u.name
        """).fetchall()

        total_workers = len(workers)
        active_workers = sum(1 for worker in workers if worker["status"] == "Active")
        inactive_workers = total_workers - active_workers
        total_tasks = sum(worker["total_tasks"] or 0 for worker in workers)
        completed_tasks = sum(worker["completed_tasks"] or 0 for worker in workers)

    finally:
        connection.close()

    return render_template(
        "admin/workers.html",
        workers=workers,
        total_workers=total_workers,
        active_workers=active_workers,
        inactive_workers=inactive_workers,
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
    )


@app.route("/admin/workers/add", methods=["POST"])
@login_required("admin")
def add_worker():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    phone = request.form.get("phone", "").strip()
    area = request.form.get("area", "").strip()
    password = request.form.get("password", "")

    if not all([name, email, phone, area, password]):
        flash("All fields are required.", "danger")
        return redirect(url_for("admin_workers"))

    if not phone.isdigit() or len(phone) != 10:
        flash("Enter a valid 10-digit phone number.", "danger")
        return redirect(url_for("admin_workers"))

    if len(password) < 8:
        flash("Password must contain at least 8 characters.", "danger")
        return redirect(url_for("admin_workers"))

    connection = get_db_connection()

    try:
        existing_user = connection.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,),
        ).fetchone()

        if existing_user:
            flash("Email address is already registered.", "danger")
            return redirect(url_for("admin_workers"))

        hashed_password = generate_password_hash(password)

        cursor = connection.execute(
            """
            INSERT INTO users (name, email, phone, password, role, status)
            VALUES (?, ?, ?, ?, 'worker', 'Active')
            """,
            (name, email, phone, hashed_password),
        )

        user_id = cursor.lastrowid

        connection.execute(
            """
            INSERT INTO workers (user_id, assigned_area, availability)
            VALUES (?, ?, 'Available')
            """,
            (user_id, area),
        )

        connection.commit()
        flash("Worker registered successfully!", "success")

    except Exception as error:
        connection.rollback()
        print("Worker Registration Error:", error)
        flash("Unable to register worker.", "danger")

    finally:
        connection.close()

    return redirect(url_for("admin_workers"))


@app.route("/admin/workers/edit", methods=["POST"])
@login_required("admin")
def edit_worker():
    worker_id = request.form.get("worker_id", type=int)
    area = request.form.get("area", "").strip()
    availability = request.form.get("availability", "").strip()

    if not worker_id or not area:
        flash("Invalid worker details.", "danger")
        return redirect(url_for("admin_workers"))

    if availability not in ["Available", "Busy"]:
        flash("Invalid availability.", "danger")
        return redirect(url_for("admin_workers"))

    connection = get_db_connection()

    try:
        connection.execute(
            """
            UPDATE workers
            SET assigned_area = ?, availability = ?
            WHERE id = ?
            """,
            (area, availability, worker_id),
        )

        connection.commit()
        flash("Worker details updated successfully!", "success")

    except Exception as error:
        connection.rollback()
        print("Edit Worker Error:", error)
        flash("Unable to update worker.", "danger")

    finally:
        connection.close()

    return redirect(url_for("admin_workers"))


@app.route("/admin/workers/status", methods=["POST"])
@login_required("admin")
def update_worker_status():
    worker_id = request.form.get("worker_id", type=int)
    new_status = request.form.get("status", "").strip()

    if not worker_id or new_status not in ["Active", "Inactive"]:
        flash("Invalid worker status.", "danger")
        return redirect(url_for("admin_workers"))

    connection = get_db_connection()

    try:
        worker = connection.execute(
            "SELECT user_id FROM workers WHERE id = ?",
            (worker_id,),
        ).fetchone()

        if not worker:
            flash("Worker not found.", "danger")
            return redirect(url_for("admin_workers"))

        connection.execute(
            """
            UPDATE users
            SET status = ?
            WHERE id = ? AND role = 'worker'
            """,
            (new_status, worker["user_id"]),
        )

        connection.commit()
        flash("Worker status updated successfully!", "success")

    except Exception as error:
        connection.rollback()
        print("Worker Status Error:", error)
        flash("Unable to update worker status.", "danger")

    finally:
        connection.close()

    return redirect(url_for("admin_workers"))


@app.route("/admin/workers/delete", methods=["POST"])
@login_required("admin")
def delete_worker():
    worker_id = request.form.get("worker_id", type=int)

    if not worker_id:
        flash("Invalid worker ID.", "danger")
        return redirect(url_for("admin_workers"))

    connection = get_db_connection()

    try:
        worker = connection.execute(
            "SELECT user_id FROM workers WHERE id = ?",
            (worker_id,),
        ).fetchone()

        if not worker:
            flash("Worker not found.", "danger")
            return redirect(url_for("admin_workers"))

        assignment = connection.execute(
            "SELECT id FROM assignments WHERE worker_id = ? LIMIT 1",
            (worker_id,),
        ).fetchone()

        if assignment:
            flash(
                "Cannot delete worker because assignment history exists. Deactivate instead.",
                "warning",
            )
            return redirect(url_for("admin_workers"))

        connection.execute("DELETE FROM workers WHERE id = ?", (worker_id,))
        connection.execute(
            "DELETE FROM users WHERE id = ? AND role = 'worker'",
            (worker["user_id"],),
        )

        connection.commit()
        flash("Worker deleted successfully!", "success")

    except Exception as error:
        connection.rollback()
        print("Delete Worker Error:", error)
        flash("Unable to delete worker.", "danger")

    finally:
        connection.close()

    return redirect(url_for("admin_workers"))


# ==========================================
# ADMIN LIVE TRACKING & REPORTS
# ==========================================
@app.route("/admin/track")
@login_required("admin")
def admin_track():
    connection = get_db_connection()

    try:
        complaints = connection.execute("""
            SELECT
                c.id,
                c.title,
                c.category,
                c.description,
                c.location,
                c.latitude,
                c.longitude,
                c.status,
                c.created_at,
                citizen.name AS citizen_name,
                (
                    SELECT worker_user.name
                    FROM assignments a
                    JOIN workers w ON a.worker_id = w.id
                    JOIN users worker_user ON w.user_id = worker_user.id
                    WHERE a.complaint_id = c.id
                    ORDER BY a.assigned_at DESC
                    LIMIT 1
                ) AS worker_name
            FROM complaints c
            JOIN users citizen ON c.citizen_id = citizen.id
            ORDER BY c.created_at DESC
        """).fetchall()

        total_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints"
        ).fetchone()[0]

        pending_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Pending'"
        ).fetchone()[0]

        assigned_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Assigned'"
        ).fetchone()[0]

        in_progress_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'In Progress'"
        ).fetchone()[0]

        resolved_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Resolved'"
        ).fetchone()[0]

    finally:
        connection.close()

    return render_template(
        "admin/track.html",
        complaints=complaints,
        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        assigned_complaints=assigned_complaints,
        in_progress_complaints=in_progress_complaints,
        resolved_complaints=resolved_complaints,
    )


@app.route("/admin/reports")
@login_required("admin")
def admin_reports():
    connection = get_db_connection()

    try:
        total_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints"
        ).fetchone()[0]

        pending_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Pending'"
        ).fetchone()[0]

        assigned_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Assigned'"
        ).fetchone()[0]

        in_progress_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'In Progress'"
        ).fetchone()[0]

        resolved_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE status = 'Resolved'"
        ).fetchone()[0]

        category_reports = connection.execute("""
            SELECT category, COUNT(*) AS total
            FROM complaints
            GROUP BY category
            ORDER BY total DESC
        """).fetchall()

        status_reports = connection.execute("""
            SELECT status, COUNT(*) AS total
            FROM complaints
            GROUP BY status
        """).fetchall()

        monthly_reports = connection.execute("""
            SELECT
                strftime('%Y-%m', created_at) AS month,
                COUNT(*) AS total
            FROM complaints
            WHERE date(created_at) >= date('now', 'start of month', '-5 months')
            GROUP BY strftime('%Y-%m', created_at)
            ORDER BY month
        """).fetchall()

        recent_complaints = connection.execute("""
            SELECT
                c.id,
                c.title,
                c.category,
                c.location,
                c.status,
                c.created_at,
                u.name AS citizen_name
            FROM complaints c
            JOIN users u ON c.citizen_id = u.id
            ORDER BY c.created_at DESC
            LIMIT 10
        """).fetchall()

        total_workers = connection.execute("""
            SELECT COUNT(*) FROM workers w
            JOIN users u ON w.user_id = u.id
            WHERE u.status = 'Active'
        """).fetchone()[0]

        worker_reports = connection.execute("""
            SELECT
                w.id AS worker_id,
                u.name AS worker_name,
                COUNT(a.id) AS assigned_tasks,
                SUM(CASE WHEN a.status = 'Completed' THEN 1 ELSE 0 END) AS completed_tasks
            FROM workers w
            JOIN users u ON w.user_id = u.id
            LEFT JOIN assignments a ON w.id = a.worker_id
            GROUP BY w.id, u.id
            ORDER BY u.name
        """).fetchall()

        category_reports = [dict(row) for row in category_reports]
        status_reports = [dict(row) for row in status_reports]
        monthly_reports = [dict(row) for row in monthly_reports]
        recent_complaints = [dict(row) for row in recent_complaints]
        worker_reports = [dict(row) for row in worker_reports]

    finally:
        connection.close()

    return render_template(
        "admin/reports.html",
        total_complaints=total_complaints,
        pending_complaints=pending_complaints,
        assigned_complaints=assigned_complaints,
        in_progress_complaints=in_progress_complaints,
        resolved_complaints=resolved_complaints,
        category_reports=category_reports,
        status_reports=status_reports,
        monthly_reports=monthly_reports,
        recent_complaints=recent_complaints,
        total_workers=total_workers,
        worker_reports=worker_reports,
    )


# ==========================================
# ADMIN USERS & SETTINGS
# ==========================================
@app.route("/admin/users")
@login_required("admin")
def admin_users():
    connection = get_db_connection()

    try:
        users = connection.execute("""
            SELECT id, name, email, phone, role, status, created_at
            FROM users
            WHERE role IN ('citizen', 'worker')
            ORDER BY created_at DESC
        """).fetchall()

        total_users = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role IN ('citizen', 'worker')"
        ).fetchone()[0]

        total_citizens = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'citizen'"
        ).fetchone()[0]

        total_workers = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role = 'worker'"
        ).fetchone()[0]

        active_users = connection.execute(
            "SELECT COUNT(*) FROM users WHERE role IN ('citizen', 'worker') AND status = 'Active'"
        ).fetchone()[0]

    finally:
        connection.close()

    return render_template(
        "admin/users.html",
        users=users,
        total_users=total_users,
        total_citizens=total_citizens,
        total_workers=total_workers,
        active_users=active_users,
    )


@app.route("/admin/users/update-status", methods=["POST"])
@login_required("admin")
def update_user_status():
    user_id = request.form.get("user_id", type=int)
    new_status = request.form.get("status", "").strip()

    if not user_id or new_status not in ["Active", "Inactive"]:
        flash("Invalid user information.", "danger")
        return redirect(url_for("admin_users"))

    connection = get_db_connection()

    try:
        user = connection.execute(
            """
            SELECT id, role
            FROM users
            WHERE id = ? AND role IN ('citizen', 'worker')
            """,
            (user_id,),
        ).fetchone()

        if user is None:
            flash("User not found.", "danger")
        else:
            connection.execute(
                "UPDATE users SET status = ? WHERE id = ?",
                (new_status, user_id),
            )
            connection.commit()
            flash(f"User account successfully {new_status.lower()}.", "success")

    except Exception as error:
        connection.rollback()
        print("Update User Status Error:", error)
        flash("Unable to update user account.", "danger")

    finally:
        connection.close()

    return redirect(url_for("admin_users"))


@app.route("/admin/settings")
@login_required("admin")
def admin_settings():
    return render_template("admin/settings.html")


@app.route("/admin/change-password", methods=["POST"])
@login_required("admin")
def change_admin_password():
    current_password = request.form.get("current_password", "")
    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")

    if not current_password or not new_password or not confirm_password:
        flash("Please fill in all password fields.", "danger")
        return redirect(url_for("admin_settings"))

    if len(new_password) < 8:
        flash("New password must contain at least 8 characters.", "danger")
        return redirect(url_for("admin_settings"))

    if new_password != confirm_password:
        flash("New passwords do not match.", "danger")
        return redirect(url_for("admin_settings"))

    connection = get_db_connection()

    try:
        admin = connection.execute(
            "SELECT password FROM users WHERE id = ? AND role = 'admin'",
            (session["user_id"],),
        ).fetchone()

        if admin is None:
            flash("Administrator account not found.", "danger")
            return redirect(url_for("admin_settings"))

        if not check_password_hash(admin["password"], current_password):
            flash("Current password is incorrect.", "danger")
            return redirect(url_for("admin_settings"))

        hashed_password = generate_password_hash(new_password)

        connection.execute(
            "UPDATE users SET password = ? WHERE id = ? AND role = 'admin'",
            (hashed_password, session["user_id"]),
        )

        connection.commit()
        flash("Password changed successfully!", "success")

    except Exception as error:
        connection.rollback()
        print("Change Admin Password Error:", error)
        flash("Unable to change password. Please try again.", "danger")

    finally:
        connection.close()

    return redirect(url_for("admin_settings"))


# ==========================================
# CITIZEN ROUTES
# ==========================================
@app.route("/citizen/dashboard")
@login_required("citizen")
def citizen_dashboard():
    connection = get_db_connection()

    try:
        user_id = session["user_id"]

        complaints = connection.execute(
            """
            SELECT *
            FROM complaints
            WHERE citizen_id = ?
            ORDER BY created_at DESC
            LIMIT 5
            """,
            (user_id,),
        ).fetchall()

        total_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE citizen_id = ?",
            (user_id,),
        ).fetchone()[0]

        resolved_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE citizen_id = ? AND status = 'Resolved'",
            (user_id,),
        ).fetchone()[0]

        pending_complaints = connection.execute(
            "SELECT COUNT(*) FROM complaints WHERE citizen_id = ? AND status = 'Pending'",
            (user_id,),
        ).fetchone()[0]

        notification_count = connection.execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
            (user_id,),
        ).fetchone()[0]

    finally:
        connection.close()

    return render_template(
        "citizen/dashboard.html",
        complaints=complaints,
        total_complaints=total_complaints,
        resolved_complaints=resolved_complaints,
        pending_complaints=pending_complaints,
        notification_count=notification_count,
    )


# ==========================================
# CITIZEN REPORT COMPLAINT (MANUAL LOCATION)
# ==========================================
@app.route("/citizen/report", methods=["GET", "POST"])
@login_required("citizen")
def report_complaint():
    if request.method == "POST":
        title = request.form.get("title", "").strip()
        category = request.form.get("category", "").strip()
        description = request.form.get("description", "").strip()
        location = request.form.get("location", "").strip()

        photo = request.files.get("photo")

        if not all([title, category, description, location]):
            flash("Please fill all required fields.", "danger")
            return redirect(url_for("report_complaint"))

        if not photo or photo.filename == "":
            flash("Please upload a garbage photograph.", "danger")
            return redirect(url_for("report_complaint"))

        allowed_extensions = {"png", "jpg", "jpeg"}
        original_filename = secure_filename(photo.filename)

        if "." not in original_filename:
            flash("Invalid image filename.", "danger")
            return redirect(url_for("report_complaint"))

        extension = original_filename.rsplit(".", 1)[1].lower()

        if extension not in allowed_extensions:
            flash("Only PNG, JPG and JPEG images are allowed.", "danger")
            return redirect(url_for("report_complaint"))

        new_filename = f"{uuid.uuid4().hex}.{extension}"
        upload_path = os.path.join(
            app.config["UPLOAD_FOLDER"],
            new_filename
        )

        connection = get_db_connection()

        try:
            photo.save(upload_path)

            connection.execute(
                """
                INSERT INTO complaints (
                    citizen_id,
                    title,
                    category,
                    description,
                    location,
                    latitude,
                    longitude,
                    photo
                )
                VALUES (?, ?, ?, ?, ?, NULL, NULL, ?)
                """,
                (
                    session["user_id"],
                    title,
                    category,
                    description,
                    location,
                    new_filename
                )
            )

            connection.commit()
            flash("Complaint submitted successfully!", "success")
            return redirect(url_for("citizen_complaints"))

        except Exception as error:
            connection.rollback()

            if os.path.exists(upload_path):
                os.remove(upload_path)

            print("Complaint Submission Error:", error)
            flash("Unable to submit complaint. Please try again.", "danger")

        finally:
            connection.close()

    return render_template("citizen/report.html")


# ==========================================
# CITIZEN MY COMPLAINTS
# ==========================================
@app.route("/citizen/complaints")
@login_required("citizen")
def citizen_complaints():
    connection = get_db_connection()

    try:
        complaints = connection.execute("""
            SELECT
                c.*,
                (
                    SELECT u.name
                    FROM assignments a
                    JOIN workers w ON a.worker_id = w.id
                    JOIN users u ON w.user_id = u.id
                    WHERE a.complaint_id = c.id
                    ORDER BY a.assigned_at DESC
                    LIMIT 1
                ) AS assigned_worker
            FROM complaints c
            WHERE c.citizen_id = ?
            ORDER BY c.created_at DESC
        """, (session["user_id"],)).fetchall()

    finally:
        connection.close()

    return render_template(
        "citizen/complaints.html",
        complaints=complaints
    )


# ==========================================
# CITIZEN PROFILE
# ==========================================
@app.route("/citizen/profile", methods=["GET", "POST"])
@login_required("citizen")
def citizen_profile():
    connection = get_db_connection()

    try:
        user_id = session["user_id"]

        if request.method == "POST":
            name = request.form.get("name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()

            if not name or not email or not phone:
                flash("Please fill all fields.", "danger")
            elif not phone.isdigit() or len(phone) != 10:
                flash("Enter a valid 10-digit phone number.", "danger")
            else:
                existing_user = connection.execute("""
                    SELECT id FROM users
                    WHERE email = ? AND id != ?
                """, (email, user_id)).fetchone()

                if existing_user:
                    flash("Email already registered.", "danger")
                else:
                    connection.execute("""
                        UPDATE users
                        SET name = ?, email = ?, phone = ?
                        WHERE id = ?
                    """, (name, email, phone, user_id))

                    connection.commit()

                    session["name"] = name
                    session["email"] = email

                    flash("Profile updated successfully!", "success")

        user = connection.execute("""
            SELECT id, name, email, phone, role
            FROM users
            WHERE id = ?
        """, (user_id,)).fetchone()

    finally:
        connection.close()

    return render_template("citizen/profile.html", user=user)


@app.route("/citizen/notifications")
@login_required("citizen")
def citizen_notifications():
    connection = get_db_connection()

    try:
        user_id = session["user_id"]

        notifications = connection.execute("""
            SELECT
                n.id,
                n.message,
                n.is_read,
                n.created_at,
                n.complaint_id,
                c.status AS complaint_status
            FROM notifications n
            LEFT JOIN complaints c
                ON c.id = n.complaint_id
            WHERE n.user_id = ?
            ORDER BY n.created_at DESC, n.id DESC
        """, (user_id,)).fetchall()

        unread_count = connection.execute("""
            SELECT COUNT(*)
            FROM notifications
            WHERE user_id = ? AND is_read = 0
        """, (user_id,)).fetchone()[0]

    finally:
        connection.close()

    return render_template(
        "citizen/notifications.html",
        notifications=notifications,
        unread_count=unread_count
    )


# =====================================================
# 3. MARK CITIZEN NOTIFICATION AS READ
# =====================================================
@app.route(
    "/citizen/notifications/read/<int:notification_id>",
    methods=["POST"]
)
@login_required("citizen")
def mark_notification_read(notification_id):
    connection = get_db_connection()

    try:
        connection.execute("""
            UPDATE notifications
            SET is_read = 1
            WHERE id = ? AND user_id = ?
        """, (
            notification_id,
            session["user_id"]
        ))

        connection.commit()
        flash("Notification marked as read.", "success")

    except Exception as error:
        connection.rollback()
        print("Notification Error:", error)
        flash("Unable to update notification.", "danger")

    finally:
        connection.close()

    return redirect(url_for("citizen_notifications"))


# ==========================================
# CITIZEN REWARDS & 4 BADGES (5, 10, 50, 100)
# ==========================================
@app.route("/citizen/rewards")
@login_required("citizen")
def citizen_rewards():
    citizen_id = session["user_id"]
    conn = get_db_connection()

    try:
        resolved_count = conn.execute("""
            SELECT COUNT(*) AS total
            FROM complaints
            WHERE citizen_id = ?
            AND status = 'Resolved'
        """, (citizen_id,)).fetchone()["total"]

        total_points = conn.execute("""
            SELECT COALESCE(SUM(points), 0) AS total
            FROM reward_transactions
            WHERE citizen_id = ?
        """, (citizen_id,)).fetchone()["total"]

        rewards = conn.execute("""
            SELECT
                reward_transactions.points,
                reward_transactions.description,
                reward_transactions.created_at,
                complaints.id AS complaint_id,
                complaints.title AS complaint_title
            FROM reward_transactions
            JOIN complaints
                ON reward_transactions.complaint_id = complaints.id
            WHERE reward_transactions.citizen_id = ?
            ORDER BY reward_transactions.created_at DESC
        """, (citizen_id,)).fetchall()
    finally:
        conn.close()

    # 4 Total Badges based on resolved complaints (5, 10, 50, 100)
    badges = [
        {
            "name": "Bronze Cleaner",
            "icon": "🥉",
            "target": 5,
            "unlocked": resolved_count >= 5,
            "description": "Complete 5 resolved complaints"
        },
        {
            "name": "Silver Cleaner",
            "icon": "🥈",
            "target": 10,
            "unlocked": resolved_count >= 10,
            "description": "Complete 10 resolved complaints"
        },
        {
            "name": "Gold Cleaner",
            "icon": "🥇",
            "target": 50,
            "unlocked": resolved_count >= 50,
            "description": "Complete 50 resolved complaints"
        },
        {
            "name": "CleanCity Champion",
            "icon": "💎",
            "target": 100,
            "unlocked": resolved_count >= 100,
            "description": "Complete 100 resolved complaints"
        }
    ]

    if resolved_count >= 100:
        badge_name = "CleanCity Champion"
        badge_icon = "💎"
        next_target = None
    elif resolved_count >= 50:
        badge_name = "Gold Cleaner"
        badge_icon = "🥇"
        next_target = 100
    elif resolved_count >= 10:
        badge_name = "Silver Cleaner"
        badge_icon = "🥈"
        next_target = 50
    elif resolved_count >= 5:
        badge_name = "Bronze Cleaner"
        badge_icon = "🥉"
        next_target = 10
    else:
        badge_name = "No Badge Yet"
        badge_icon = "🏅"
        next_target = 5

    return render_template(
        "citizen/citizenrewards.html",
        resolved_count=resolved_count,
        total_points=total_points,
        rewards=rewards,
        badges=badges,
        badge_name=badge_name,
        badge_icon=badge_icon,
        next_target=next_target
    )


# ==========================================
# WORKER ROUTES
# ==========================================
@app.route("/worker/dashboard")
@login_required("worker")
def worker_dashboard():
    connection = get_db_connection()

    try:
        worker = connection.execute(
            "SELECT id FROM workers WHERE user_id = ?",
            (session["user_id"],),
        ).fetchone()

        if not worker:
            flash("Worker profile not found.", "danger")
            return redirect(url_for("logout"))

        worker_id = worker["id"]

        tasks = connection.execute(
            """
            SELECT
                a.id AS assignment_id,
                a.status AS assignment_status,
                a.assigned_at,
                c.id AS complaint_id,
                c.title,
                c.category,
                c.description,
                c.location,
                c.status AS complaint_status
            FROM assignments a
            JOIN complaints c ON a.complaint_id = c.id
            WHERE a.worker_id = ?
            ORDER BY a.assigned_at DESC
            """,
            (worker_id,),
        ).fetchall()

        total_tasks = len(tasks)
        completed_tasks = sum(
            1 for task in tasks if task["assignment_status"] == "Completed"
        )
        progress_tasks = sum(
            1 for task in tasks if task["assignment_status"] == "In Progress"
        )
        assigned_tasks = sum(
            1 for task in tasks if task["assignment_status"] == "Assigned"
        )

    finally:
        connection.close()

    return render_template(
        "worker/dashboard.html",
        tasks=tasks,
        total_tasks=total_tasks,
        completed_tasks=completed_tasks,
        progress_tasks=progress_tasks,
        assigned_tasks=assigned_tasks,
    )


@app.route("/worker/tasks")
@login_required("worker")
def worker_tasks():
    connection = get_db_connection()

    try:
        worker = connection.execute(
            "SELECT id FROM workers WHERE user_id = ?",
            (session["user_id"],),
        ).fetchone()

        if not worker:
            flash("Worker profile not found.", "danger")
            return redirect(url_for("logout"))

        tasks = connection.execute(
            """
            SELECT
                a.id AS assignment_id,
                a.status AS assignment_status,
                a.assigned_at,
                a.completed_at,
                c.id AS complaint_id,
                c.title,
                c.category,
                c.description,
                c.location,
                c.photo
            FROM assignments a
            JOIN complaints c ON a.complaint_id = c.id
            WHERE a.worker_id = ?
            ORDER BY a.assigned_at DESC
            """,
            (worker["id"],),
        ).fetchall()

    finally:
        connection.close()

    return render_template("worker/tasks.html", tasks=tasks)


# ==========================================
# WORKER TASK UPDATE WITH NOTIFICATION & REWARD
# ==========================================
@app.route("/worker/tasks/update", methods=["POST"])
@login_required("worker")
def update_worker_task():
    assignment_id = request.form.get("assignment_id", type=int)
    new_status = request.form.get("status", "").strip()

    if not assignment_id or new_status not in [
        "In Progress", "Completed"
    ]:
        flash("Invalid task update.", "danger")
        return redirect(url_for("worker_tasks"))

    connection = get_db_connection()

    try:
        worker = connection.execute("""
            SELECT id
            FROM workers
            WHERE user_id = ?
        """, (session["user_id"],)).fetchone()

        if not worker:
            flash("Worker profile not found.", "danger")
            return redirect(url_for("logout"))

        assignment = connection.execute("""
            SELECT
                a.id,
                a.complaint_id,
                a.status,
                c.citizen_id,
                c.title
            FROM assignments a
            JOIN complaints c
                ON c.id = a.complaint_id
            WHERE a.id = ? AND a.worker_id = ?
        """, (
            assignment_id,
            worker["id"]
        )).fetchone()

        if not assignment:
            flash("Task not found or access denied.", "danger")
            return redirect(url_for("worker_tasks"))

        if assignment["status"] == "Completed":
            flash("This task is already completed.", "warning")
            return redirect(url_for("worker_tasks"))

        if new_status == "In Progress":
            if assignment["status"] == "In Progress":
                flash("Task is already in progress.", "info")
                return redirect(url_for("worker_tasks"))

            connection.execute("""
                UPDATE assignments
                SET status = 'In Progress'
                WHERE id = ?
            """, (assignment_id,))

            connection.execute("""
                UPDATE complaints
                SET status = 'In Progress'
                WHERE id = ?
            """, (assignment["complaint_id"],))

            message = (
                f"Collection work for '{assignment['title']}' "
                "is now in progress."
            )

        else:
            connection.execute("""
                UPDATE assignments
                SET status = 'Completed',
                    completed_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (assignment_id,))

            connection.execute("""
                UPDATE complaints
                SET status = 'Resolved'
                WHERE id = ?
            """, (assignment["complaint_id"],))

            reward_added = award_citizen_reward(
                connection,
                assignment["complaint_id"],
                assignment["citizen_id"]
            )

            if reward_added:
                message = (
                    f"Your complaint '{assignment['title']}' "
                    "has been successfully resolved by the worker. You earned +10 reward points!"
                )
            else:
                message = (
                    f"Your complaint '{assignment['title']}' "
                    "has been successfully resolved by the worker."
                )

        connection.execute("""
            INSERT INTO notifications (
                user_id,
                complaint_id,
                message,
                is_read
            )
            VALUES (?, ?, ?, 0)
        """, (
            assignment["citizen_id"],
            assignment["complaint_id"],
            message
        ))

        connection.commit()
        flash("Task updated successfully! Citizen notified.", "success")

    except Exception as error:
        connection.rollback()
        print("Worker Task Update Error:", error)
        flash("Unable to update task.", "danger")

    finally:
        connection.close()

    return redirect(url_for("worker_tasks"))


if __name__ == "__main__":
    create_tables()
    create_reward_table()
    app.run(debug=True)