import json
import os
import sys
import uuid
from functools import wraps

# Force Python to use the virtual environment's packages.
venv_site_packages = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "venv", "Lib", "site-packages")
)
if os.path.exists(venv_site_packages) and venv_site_packages not in sys.path:
    sys.path.insert(0, venv_site_packages)

import numpy as np
import pymysql
from flask import jsonify, redirect, render_template, request, send_from_directory, session, url_for
from flask import Flask
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from enroll import BiometricEnrollmentSystem
from member5 import (
    COSINE_WEIGHT,
    DB_CONFIG,
    EUCLIDEAN_WEIGHT,
    FEATURES,
    VERIFICATION_THRESHOLD,
    process_verification_pipeline,
)
from register import extract_details, extract_text_from_id, save_registration_to_db

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
FRONTEND_DIR = os.path.join(PROJECT_DIR, "frontend")
UPLOAD_DIR = os.path.join(BASE_DIR, "temp_images", "uploads")
ALLOWED_IMAGE_EXTENSIONS = {"png", "jpg", "jpeg", "bmp", "webp"}

app = Flask(
    __name__,
    template_folder=FRONTEND_DIR,
    static_folder=None,
)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "change-this-secret-key")


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return jsonify({"ok": False, "message": "Authentication required"}), 401
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return jsonify({"ok": False, "message": "Authentication required"}), 401
        if session.get("role") != "ADMIN":
            return jsonify({"ok": False, "message": "Admin access required"}), 403
        return view(*args, **kwargs)

    return wrapped


def page_login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("logged_in"):
            return redirect(url_for("login"))
        return _no_cache_response(view(*args, **kwargs))

    return wrapped


def _no_cache_response(response):
    response = app.make_response(response)
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    response.headers["Expires"] = "0"
    return response


def _ensure_upload_dir():
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def _allowed_image(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def _save_uploaded_image(file_storage, field_name):
    if file_storage is None or not file_storage.filename:
        raise ValueError(f"Missing uploaded image field: {field_name}")
    if not _allowed_image(file_storage.filename):
        raise ValueError("Unsupported image type. Use PNG, JPG, JPEG, BMP, or WEBP.")

    _ensure_upload_dir()
    filename = secure_filename(file_storage.filename)
    unique_name = f"{uuid.uuid4().hex}_{filename}"
    path = os.path.join(UPLOAD_DIR, unique_name)
    file_storage.save(path)
    return path


def _parse_ratios(raw_ratios):
    if not raw_ratios:
        raise ValueError("Missing face ratios. Capture face before completing registration.")

    ratios = json.loads(raw_ratios) if isinstance(raw_ratios, str) else raw_ratios
    if not isinstance(ratios, list) or len(ratios) != 5:
        raise ValueError("Invalid face ratios payload.")

    return [float(value) for value in ratios]


def _db_config():
    return {
        "host": os.environ.get("DB_HOST", DB_CONFIG.get("host", "localhost")),
        "user": os.environ.get("DB_USER", DB_CONFIG.get("user", "root")),
        "password": os.environ.get("DB_PASSWORD", DB_CONFIG.get("password", "")),
        "database": os.environ.get("DB_NAME", DB_CONFIG.get("database", "DBTest2")),
    }


def _db_connection():
    return pymysql.connect(
        host=_db_config()["host"],
        user=_db_config()["user"],
        password=_db_config()["password"],
        database=_db_config()["database"],
        cursorclass=pymysql.cursors.DictCursor,
    )


def _table_columns(cursor, table_name):
    cursor.execute(f"SHOW COLUMNS FROM {table_name}")
    return {row["Field"] for row in cursor.fetchall()}


def _current_user_label():
    if session.get("role") == "ADMIN":
        return "Admin"
    return "Center User"


def _log_activity(action, description, user_id=None):
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                columns = _table_columns(cursor, "activity_logs")
                values = {}
                if "user_id" in columns:
                    values["user_id"] = user_id or session.get("user_id")
                if "action" in columns:
                    values["action"] = action
                if "description" in columns:
                    values["description"] = description
                if "ip_address" in columns:
                    values["ip_address"] = request.remote_addr
                if not values:
                    return
                field_list = ", ".join(values.keys())
                placeholders = ", ".join(["%s"] * len(values))
                cursor.execute(
                    f"INSERT INTO activity_logs ({field_list}) VALUES ({placeholders})",
                    list(values.values()),
                )
                conn.commit()
    except Exception as exc:
        print("ACTIVITY LOG ERROR:", exc)


def _setting_defaults():
    return {
        "similarity_threshold": VERIFICATION_THRESHOLD,
        "euclidean_threshold": VERIFICATION_THRESHOLD,
        "auto_refresh_seconds": 5,
    }


def _get_settings():
    settings = _setting_defaults()
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                columns = _table_columns(cursor, "system_settings")
                if {"setting_key", "setting_value"}.issubset(columns):
                    cursor.execute("SELECT setting_key, setting_value FROM system_settings")
                    for row in cursor.fetchall():
                        key = row.get("setting_key")
                        if key in settings:
                            settings[key] = _coerce_setting_value(key, row.get("setting_value"))
                else:
                    selected = [key for key in settings if key in columns]
                    if selected:
                        cursor.execute(f"SELECT {', '.join(selected)} FROM system_settings LIMIT 1")
                        row = cursor.fetchone() or {}
                        for key in selected:
                            settings[key] = _coerce_setting_value(key, row.get(key))
    except Exception as exc:
        print("SETTINGS READ ERROR:", exc)
    return settings


def _coerce_setting_value(key, value):
    if value is None:
        return _setting_defaults()[key]
    try:
        if key == "auto_refresh_seconds":
            return int(value)
        return float(value)
    except (TypeError, ValueError):
        return _setting_defaults()[key]


def _update_settings(payload):
    allowed = _setting_defaults()
    updates = {
        key: payload[key]
        for key in allowed
        if key in payload and payload[key] not in (None, "")
    }
    if not updates:
        return _get_settings()

    with _db_connection() as conn:
        with conn.cursor() as cursor:
            columns = _table_columns(cursor, "system_settings")
            if {"setting_key", "setting_value"}.issubset(columns):
                for key, value in updates.items():
                    cursor.execute(
                        """
                        INSERT INTO system_settings (setting_key, setting_value)
                        VALUES (%s, %s)
                        ON DUPLICATE KEY UPDATE setting_value = VALUES(setting_value)
                        """,
                        (key, value),
                    )
            else:
                set_columns = [key for key in updates if key in columns]
                if set_columns:
                    cursor.execute("SELECT COUNT(*) AS count FROM system_settings")
                    has_row = cursor.fetchone()["count"] > 0
                    if has_row:
                        assignments = ", ".join(f"{key} = %s" for key in set_columns)
                        cursor.execute(
                            f"UPDATE system_settings SET {assignments} LIMIT 1",
                            [updates[key] for key in set_columns],
                        )
                    else:
                        cursor.execute(
                            f"INSERT INTO system_settings ({', '.join(set_columns)}) VALUES ({', '.join(['%s'] * len(set_columns))})",
                            [updates[key] for key in set_columns],
                        )
            conn.commit()
    return _get_settings()


def _mark_person_created_by(person_id):
    if not person_id or not session.get("user_id"):
        return
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                columns = _table_columns(cursor, "person")
                if "created_by" in columns:
                    cursor.execute(
                        "UPDATE person SET created_by = %s WHERE person_id = %s",
                        (session["user_id"], person_id),
                    )
                    conn.commit()
    except Exception as exc:
        print("CREATED_BY UPDATE ERROR:", exc)


def _insert_verification_history(result):
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                columns = _table_columns(cursor, "verification_history")
                values = {}
                if "verified_by" in columns:
                    values["verified_by"] = session.get("user_id")
                if "person_id" in columns and result.get("matched_person_id"):
                    values["person_id"] = result.get("matched_person_id")
                if "matched_user" in columns:
                    values["matched_user"] = result.get("matched_user")
                if "verification_status" in columns:
                    values["verification_status"] = result.get("status")
                elif "status" in columns:
                    values["status"] = result.get("status")
                if "euclidean_similarity" in columns:
                    values["euclidean_similarity"] = result.get("euclidean_similarity")
                if "cosine_similarity" in columns:
                    values["cosine_similarity"] = result.get("cosine_similarity")
                if "final_score" in columns:
                    values["final_score"] = result.get("final_score")
                elif "final_similarity_score" in columns:
                    values["final_similarity_score"] = result.get("final_score")
                if not values:
                    return
                cursor.execute(
                    f"INSERT INTO verification_history ({', '.join(values.keys())}) VALUES ({', '.join(['%s'] * len(values))})",
                    list(values.values()),
                )
                conn.commit()
    except Exception as exc:
        print("VERIFICATION HISTORY ERROR:", exc)


def _count_table(cursor, table_name):
    cursor.execute(f"SELECT COUNT(*) AS count FROM {table_name}")
    return cursor.fetchone()["count"]


def _fetch_records(cursor, query, limit, identity_join_column):
    sql = f"""
        SELECT
            p.person_id,
            p.user_code,
            p.created_at AS registration_date,
            i.full_name,
            i.document_type,
            i.issuing_authority,
            i.document_number,
            i.dob,
            i.gender,
            u.username AS created_by_username
        FROM person p
        LEFT JOIN identity_information i ON i.{identity_join_column} = p.person_id
        LEFT JOIN users u ON u.user_id = p.created_by
    """
    params = []
    if query:
        sql += """
            WHERE p.user_code LIKE %s
               OR i.full_name LIKE %s
               OR i.document_number LIKE %s
               OR i.document_type LIKE %s
               OR u.username LIKE %s
        """
        like_query = f"%{query}%"
        params.extend([like_query, like_query, like_query, like_query, like_query])
    sql += " ORDER BY p.person_id DESC LIMIT %s"
    params.append(limit)

    cursor.execute(sql, params)
    return cursor.fetchall()


def _fetch_user_code(person_id):
    if not person_id:
        return None
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT user_code FROM person WHERE person_id = %s", (person_id,))
                row = cursor.fetchone()
                return row["user_code"] if row else None
    except Exception:
        return None


def _normalize_verification_result(result):
    status = result.get("verification_status") or result.get("status") or "UNKNOWN"
    identity = result.get("identity_details") or {}
    matched_person_id = (
        result.get("matched_person_id")
        or identity.get("person_id")
        or identity.get("identity_id")
        or result.get("matched_feature_id")
    )
    matched_user = _fetch_user_code(matched_person_id)
    if not matched_user and matched_person_id:
        matched_user = f"USER_{int(matched_person_id):03d}"

    return {
        "verified": status == "VERIFIED",
        "matched_user": matched_user,
        "matched_person_id": matched_person_id,
        "matched_feature_id": result.get("matched_feature_id"),
        "full_name": identity.get("full_name"),
        "document_type": identity.get("document_type"),
        "issuing_authority": identity.get("issuing_authority"),
        "document_number": identity.get("document_number"),
        "dob": identity.get("dob"),
        "gender": identity.get("gender"),
        "address": identity.get("address"),
        "euclidean_distance": result.get("euclidean_distance"),
        "euclidean_similarity": result.get("euclidean_similarity"),
        "cosine_similarity": result.get("cosine_similarity"),
        "final_score": result.get("final_score"),
        "threshold": VERIFICATION_THRESHOLD,
        "status": status,
    }


@app.route("/")
def home():
    if not session.get("logged_in"):
        return redirect(url_for("login"))
    return redirect(url_for("dashboard"))


@app.route("/login")
def login():
    if session.get("logged_in"):
        return redirect(url_for("dashboard"))
    return _no_cache_response(render_template("index.html"))


@app.route("/dashboard")
@page_login_required
def dashboard():
    return render_template("dashboard.html")


@app.route("/registration")
@app.route("/register")
@app.route("/verification")
@app.route("/verify")
@app.route("/records")
@app.route("/settings")
@app.route("/accounts")
@app.route("/user-management")
@app.route("/activity-logs")
@page_login_required
def protected_page_alias():
    if request.path in {"/accounts", "/user-management"} and session.get("role") != "ADMIN":
        return redirect(url_for("dashboard"))
    return render_template("dashboard.html")


@app.route("/logout")
def logout():
    username = session.get("username")
    user_id = session.get("user_id")
    label = _current_user_label()
    if session.get("logged_in"):
        _log_activity("Logout", f"{label} {username} logged out", user_id)
    session.clear()
    return redirect(url_for("login"))


@app.route("/css/<path:filename>")
def frontend_css(filename):
    return send_from_directory(os.path.join(FRONTEND_DIR, "css"), filename)


@app.route("/js/<path:filename>")
def frontend_js(filename):
    return send_from_directory(os.path.join(FRONTEND_DIR, "js"), filename)


@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    if not session.get("logged_in"):
        return jsonify({"ok": False, "authenticated": False}), 401
    return jsonify(
        {
            "ok": True,
            "authenticated": True,
            "user": {
                "user_id": session.get("user_id"),
                "username": session.get("username"),
                "role": session.get("role"),
                "center_name": session.get("center_name"),
            },
        }
    )


@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    payload = request.get_json(silent=True) or request.form
    username = (payload.get("username") or "").strip()
    password = payload.get("password") or ""
    if not username or not password:
        return jsonify({"ok": False, "message": "Username and password are required"}), 400

    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT * FROM users WHERE username = %s", (username,))
                user = cursor.fetchone()
        if not user or not check_password_hash(user.get("password_hash", ""), password):
            return jsonify({"ok": False, "message": "Invalid username or password"}), 401
        if str(user.get("is_active", 1)).upper() not in {"ACTIVE", "1", "TRUE"}:
            return jsonify({"ok": False, "message": "User account is inactive"}), 403

        session.clear()
        session["logged_in"] = True
        session["user_id"] = user.get("user_id")
        session["username"] = user.get("username")
        session["role"] = user.get("role")
        session["center_name"] = user.get("center_name")
        _log_activity("Login", f"{_current_user_label()} {session['username']} logged in", user.get("user_id"))
        return jsonify(
            {
                "ok": True,
                "user": {
                    "user_id": session["user_id"],
                    "username": session["username"],
                    "role": session["role"],
                    "center_name": session.get("center_name"),
                },
            }
        )
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 500


@app.route("/api/auth/logout", methods=["POST"])
@login_required
def auth_logout():
    username = session.get("username")
    user_id = session.get("user_id")
    label = _current_user_label()
    _log_activity("Logout", f"{label} {username} logged out", user_id)
    session.clear()
    return jsonify({"ok": True})


@app.route("/api/accounts", methods=["GET"])
@admin_required
def list_accounts():
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        user_id,
                        username,
                        full_name,
                        center_name,
                        role,
                        phone,
                        email,
                        is_active,
                        created_at,
                        last_login
                    FROM users
                    ORDER BY created_at DESC
                    """
                )
                users = cursor.fetchall()
                for user in users:
                    if user.get("created_at") is not None:
                        user["created_at"] = str(user["created_at"])
                    if user.get("last_login") is not None:
                        user["last_login"] = str(user["last_login"])
        return jsonify({"ok": True, "users": users})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 500


@app.route("/api/accounts", methods=["POST"])
@admin_required
def create_account():
    payload = request.get_json(silent=True) or {}
    required = ["username", "password", "role"]
    if any(not payload.get(field) for field in required):
        return jsonify({"ok": False, "message": "Username, password, and role are required"}), 400

    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                columns = _table_columns(cursor, "users")
                values = {
                    "username": payload.get("username"),
                    "password_hash": generate_password_hash(payload.get("password")),
                    "role": payload.get("role"),
                }
                for field in ["full_name", "center_name", "phone", "email"]:
                    if field in columns:
                        values[field] = payload.get(field) or None
                if "is_active" in columns:
                    values["is_active"] = 1 if str(payload.get("is_active", "1")).upper() in {"1", "TRUE", "ACTIVE"} else 0
                cursor.execute(
                    f"INSERT INTO users ({', '.join(values.keys())}) VALUES ({', '.join(['%s'] * len(values))})",
                    list(values.values()),
                )
                conn.commit()
                user_id = cursor.lastrowid
        _log_activity("Update", f"Admin created user {payload.get('username')}")
        return jsonify({"ok": True, "user_id": user_id})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.route("/api/accounts/<int:user_id>", methods=["PUT"])
@admin_required
def update_account(user_id):
    payload = request.get_json(silent=True) or {}
    editable = ["username", "full_name", "center_name", "phone", "email", "role"]
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                columns = _table_columns(cursor, "users")
                updates = {field: payload[field] for field in editable if field in columns and field in payload}
                if "is_active" in columns and "is_active" in payload:
                    updates["is_active"] = 1 if str(payload.get("is_active")).upper() in {"1", "TRUE", "ACTIVE"} else 0
                if not updates:
                    return jsonify({"ok": False, "message": "No editable fields supplied"}), 400
                assignments = ", ".join(f"{field} = %s" for field in updates)
                cursor.execute(
                    f"UPDATE users SET {assignments} WHERE user_id = %s",
                    list(updates.values()) + [user_id],
                )
                conn.commit()
        _log_activity("Update", f"Admin updated user {user_id}")
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.route("/api/accounts/<int:user_id>/status", methods=["POST"])
@admin_required
def set_account_status(user_id):
    payload = request.get_json(silent=True) or {}
    is_active = payload.get("is_active")
    if is_active is None:
        return jsonify({"ok": False, "message": "is_active is required"}), 400
    is_active = 1 if str(is_active).upper() in {"1", "TRUE", "ACTIVE"} else 0
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("UPDATE users SET is_active = %s WHERE user_id = %s", (is_active, user_id))
                conn.commit()
        action = "activated" if is_active else "deactivated"
        _log_activity("Update", f"Admin {action} user {user_id}")
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.route("/api/accounts/<int:user_id>/reset-password", methods=["POST"])
@admin_required
def reset_account_password(user_id):
    payload = request.get_json(silent=True) or {}
    password = payload.get("password")
    if not password:
        return jsonify({"ok": False, "message": "New password is required"}), 400
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "UPDATE users SET password_hash = %s WHERE user_id = %s",
                    (generate_password_hash(password), user_id),
                )
                conn.commit()
        _log_activity("Update", f"Admin reset password for user {user_id}")
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.route("/api/accounts/<int:user_id>", methods=["DELETE"])
@admin_required
def delete_account(user_id):
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("DELETE FROM users WHERE user_id = %s", (user_id,))
                conn.commit()
        _log_activity("Delete", f"Admin deleted user {user_id}")
        return jsonify({"ok": True})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.route("/api/settings", methods=["GET"])
@login_required
def get_settings():
    return jsonify({"ok": True, "settings": _get_settings(), "can_update": session.get("role") == "ADMIN"})


@app.route("/api/settings", methods=["PUT"])
@admin_required
def update_settings():
    try:
        settings = _update_settings(request.get_json(silent=True) or {})
        _log_activity("Update", "Admin updated system settings")
        return jsonify({"ok": True, "settings": settings})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


@app.route("/api/health", methods=["GET"])
@login_required
def health():
    required_tables = {"person", "facial_features", "identity_information"}
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SHOW TABLES")
                rows = cursor.fetchall()
                existing = {next(iter(row.values())) for row in rows}
                missing = sorted(required_tables - existing)

        return jsonify(
            {
                "ok": not missing,
                "database": _db_config()["database"],
                "missing_tables": missing,
            }
        )
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 500


@app.route("/api/summary", methods=["GET"])
@login_required
def summary():
    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                return jsonify(
                    {
                        "ok": True,
                        "registered_persons": _count_table(cursor, "person"),
                        "feature_records": _count_table(cursor, "facial_features"),
                        "identity_records": _count_table(cursor, "identity_information"),
                        "threshold": _get_settings().get("similarity_threshold", VERIFICATION_THRESHOLD),
                    }
                )
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 500


@app.route("/api/records", methods=["GET"])
@login_required
def records():
    query = request.args.get("q", "").strip()
    limit = min(int(request.args.get("limit", 100)), 500)

    try:
        with _db_connection() as conn:
            with conn.cursor() as cursor:
                try:
                    rows = _fetch_records(cursor, query, limit, "person_id")
                except Exception:
                    rows = _fetch_records(cursor, query, limit, "identity_id")
                for row in rows:
                    if row.get("dob") is not None:
                        row["dob"] = str(row["dob"])
                    if row.get("registration_date") is not None:
                        row["registration_date"] = str(row["registration_date"])
        return jsonify({"ok": True, "records": rows})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 500


# -----------------------------
# FACE CAPTURE
# -----------------------------
@app.route("/api/register/capture-face", methods=["POST"])
@login_required
def capture_face():
    print("CAPTURE ROUTE HIT")

    try:
        system = BiometricEnrollmentSystem(temp_dir="temp_images")
        captured = system.capture_images()

        if not captured:
            return jsonify({"ok": False, "message": "Capture cancelled"}), 400

        angle_ratios = {}
        for angle in ["front", "left", "right"]:
            frames_list = system.captured_angle_frames[angle]
            ratios_for_frames = []

            for frame in frames_list:
                aligned_img = system.align_and_crop_face_frame(frame)
                ratios = system.calculate_ratios_from_image(aligned_img)
                ratios_for_frames.append(ratios)

            angle_ratios[angle] = np.mean(ratios_for_frames, axis=0)

        master_ratios = np.mean(list(angle_ratios.values()), axis=0).tolist()

        return jsonify({"ok": True, "ratios": master_ratios})
    except Exception as exc:
        print("CAPTURE ERROR:", exc)
        return jsonify({"ok": False, "message": str(exc)}), 500


# -----------------------------
# OCR PREVIEW
# -----------------------------
@app.route("/api/ocr-preview", methods=["POST"])
@login_required
def ocr_preview():
    try:
        image_path = _save_uploaded_image(request.files.get("id_image"), "id_image")
        raw_text = extract_text_from_id(image_path)
        details = extract_details(raw_text)
        return jsonify({"ok": True, "raw_text": raw_text, "identity": details})
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


# -----------------------------
# COMPLETE REGISTRATION
# -----------------------------
@app.route("/api/register/complete", methods=["POST"])
@login_required
def complete_registration():
    try:
        ratios = _parse_ratios(request.form.get("ratios"))
        image_path = _save_uploaded_image(request.files.get("id_image"), "id_image")

        raw_text = extract_text_from_id(image_path)
        details = extract_details(raw_text)
        db_result = save_registration_to_db(ratios, details)

        if not db_result:
            return jsonify({"ok": False, "message": "Database registration failed."}), 500

        person_id, user_code = db_result
        _mark_person_created_by(person_id)
        _log_activity("Registration", f"{_current_user_label()} registered {user_code}")

        return jsonify(
            {
                "ok": True,
                "message": "Registration successful",
                "person_id": person_id,
                "user_code": user_code,
                "ratios": ratios,
                "identity": details,
                "raw_ocr_text": raw_text,
            }
        )
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc)}), 400


# -----------------------------
# VERIFY PERSON
# -----------------------------
@app.route("/api/verify", methods=["POST"])
@login_required
def verify_person_route():
    try:
        image = request.files.get("id_image") or request.files.get("verify_image")
        image_path = _save_uploaded_image(image, "id_image")
        DB_CONFIG.update(_db_config())
        raw_result = json.loads(process_verification_pipeline(image_path))
        normalized_result = _normalize_verification_result(raw_result)
        _insert_verification_history(normalized_result)
        target = normalized_result.get("matched_user") or "an uploaded ID"
        _log_activity("Verification", f"{_current_user_label()} verified {target}: {normalized_result.get('status')}")

        http_status = 200 if normalized_result["status"] != "ERROR" else 500
        return jsonify({"ok": http_status == 200, **normalized_result}), http_status
    except Exception as exc:
        return jsonify({"ok": False, "message": str(exc), "status": "ERROR"}), 400


if __name__ == "__main__":
    app.run(debug=True, port=5001)
