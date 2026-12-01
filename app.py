"""TransitPulse Flask application — Render-ready entry point (`app:app`)."""
import csv
import io
import os
import secrets
from datetime import datetime
from functools import wraps
from pathlib import Path

from flask import (Flask, flash, jsonify, redirect, render_template, request,
                   send_file, session, url_for)
from sqlalchemy import func, text
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from models import db, User, Dataset, TransportRecord, AnalysisRun
from data_processor import process_csv

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
ALLOWED_EXTENSIONS = {"csv"}

def database_url():
    """Accept Render PostgreSQL URLs and local SQLite fallback."""
    raw = os.getenv("DATABASE_URL", "").strip()
    if not raw:
        return "sqlite:///" + str(BASE_DIR / "transitpulse.db")
    if raw.startswith("postgres://"):
        raw = "postgresql+psycopg://" + raw[len("postgres://"):]
    elif raw.startswith("postgresql://"):
        raw = "postgresql+psycopg://" + raw[len("postgresql://"):]
    return raw

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
    SQLALCHEMY_DATABASE_URI=database_url(),
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SQLALCHEMY_ENGINE_OPTIONS={"pool_pre_ping": True},
    MAX_CONTENT_LENGTH=10 * 1024 * 1024,
    UPLOAD_FOLDER=str(UPLOAD_DIR),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv("COOKIE_SECURE", "false").lower() == "true",
)
db.init_app(app)

def initialize_database():
    """Create tables and optionally provision an admin from Render env vars."""
    with app.app_context():
        db.create_all()
        admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
        admin_password = os.getenv("ADMIN_PASSWORD", "")
        if admin_email and admin_password and not User.query.filter_by(email=admin_email).first():
            admin = User(name=os.getenv("ADMIN_NAME", "Administrator"),
                         email=admin_email,
                         password_hash=generate_password_hash(admin_password),
                         role="admin")
            db.session.add(admin)
            db.session.commit()

initialize_database()

def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return view(*args, **kwargs)
    return wrapped

def admin_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if session.get("role") != "admin":
            flash("Administrator access is required.", "warning")
            return redirect(url_for("dashboard"))
        return view(*args, **kwargs)
    return wrapped

@app.get("/health")
def health():
    try:
        db.session.execute(text("SELECT 1"))
        return jsonify(status="ok", database="connected"), 200
    except Exception:
        app.logger.exception("Health check database failure")
        return jsonify(status="error", database="unavailable"), 503

@app.get("/")
def index():
    return render_template("index.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, a valid email, and a password of at least 8 characters.", "danger")
        elif User.query.filter_by(email=email).first():
            flash("An account with that email already exists.", "danger")
        else:
            db.session.add(User(name=name, email=email,
                                password_hash=generate_password_hash(password)))
            db.session.commit()
            flash("Registration successful. Please sign in.", "success")
            return redirect(url_for("login"))
    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash, request.form.get("password", "")):
            session.clear()
            session.update(user_id=user.id, user_name=user.name, role=user.role)
            return redirect(url_for("dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("login.html")

@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))

@app.get("/dashboard")
@login_required
def dashboard():
    uid = session["user_id"]
    base_query = TransportRecord.query.join(Dataset).filter(Dataset.owner_id == uid)
    total_records = base_query.count()
    total_routes = (db.session.query(func.count(func.distinct(TransportRecord.route_id)))
                    .join(Dataset).filter(Dataset.owner_id == uid).scalar() or 0)
    total_passengers = (db.session.query(func.sum(TransportRecord.passenger_count))
                        .join(Dataset).filter(Dataset.owner_id == uid).scalar() or 0)
    total_trips = (db.session.query(func.sum(TransportRecord.trip_count))
                   .join(Dataset).filter(Dataset.owner_id == uid).scalar() or 0)
    latest = Dataset.query.filter_by(owner_id=uid).order_by(Dataset.created_at.desc()).limit(5).all()
    return render_template("dashboard.html", total_records=total_records,
                           total_routes=total_routes, total_passengers=int(total_passengers),
                           total_trips=int(total_trips), latest=latest)

@app.get("/datasets")
@login_required
def datasets():
    items = Dataset.query.filter_by(owner_id=session["user_id"]).order_by(Dataset.created_at.desc()).all()
    return render_template("datasets.html", datasets=items)

@app.post("/upload-dataset")
@login_required
def upload_dataset():
    file = request.files.get("dataset")
    if not file or not file.filename:
        flash("Choose a CSV file first.", "danger")
        return redirect(url_for("datasets"))
    filename = secure_filename(file.filename)
    if not filename or "." not in filename or filename.rsplit(".", 1)[1].lower() not in ALLOWED_EXTENSIONS:
        flash("Only CSV files are supported.", "danger")
        return redirect(url_for("datasets"))
    temp_path = UPLOAD_DIR / f"{session['user_id']}_{secrets.token_hex(8)}_{filename}"
    try:
        file.save(temp_path)
        _preview, records, stats = process_csv(str(temp_path))
        dataset = Dataset(name=filename, owner_id=session["user_id"],
                          record_count=len(records), status="Processed")
        db.session.add(dataset)
        db.session.flush()
        db.session.add_all([TransportRecord(dataset_id=dataset.id, **row) for row in records])
        db.session.add(AnalysisRun(dataset_id=dataset.id,
                                   mapper_pairs=stats["mapper_pairs"],
                                   reducer_groups=stats["reducer_groups"],
                                   duration_ms=stats["duration_ms"]))
        db.session.commit()
        flash(f"Dataset processed successfully: {len(records)} valid records.", "success")
    except Exception as exc:
        db.session.rollback()
        app.logger.exception("Dataset upload/processing failed")
        flash(f"Could not process the CSV. Check its columns and values. Details: {exc}", "danger")
    finally:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            app.logger.warning("Could not remove temporary upload: %s", temp_path)
    return redirect(url_for("datasets"))

@app.get("/map")
@login_required
def map_view():
    return render_template("map.html")

@app.get("/analytics")
@login_required
def analytics():
    return render_template("analytics.html")

@app.get("/api/analytics")
@login_required
def api_analytics():
    uid = session["user_id"]
    rows = TransportRecord.query.join(Dataset).filter(Dataset.owner_id == uid).all()
    by_route, by_hour, by_stop = {}, {}, {}
    for row in rows:
        by_route[row.route_name] = by_route.get(row.route_name, 0) + row.passenger_count
        by_hour[row.travel_hour] = by_hour.get(row.travel_hour, 0) + row.passenger_count
        by_stop[row.stop_name] = by_stop.get(row.stop_name, 0) + row.passenger_count
    return jsonify({
        "routes": sorted([{"name": k, "passengers": v} for k, v in by_route.items()],
                          key=lambda item: -item["passengers"])[:12],
        "hours": [{"hour": f"{hour:02d}:00", "passengers": by_hour.get(hour, 0)} for hour in range(24)],
        "stops": sorted([{"name": k, "passengers": v} for k, v in by_stop.items()],
                         key=lambda item: -item["passengers"])[:12],
        "record_count": len(rows),
    })

@app.get("/api/map-data")
@login_required
def api_map_data():
    uid = session["user_id"]
    rows = TransportRecord.query.join(Dataset).filter(Dataset.owner_id == uid).all()
    points = [{"route": row.route_name, "stop": row.stop_name,
               "lat": row.latitude, "lon": row.longitude,
               "passengers": row.passenger_count}
              for row in rows if row.latitude is not None and row.longitude is not None]
    return jsonify(points)

@app.get("/admin")
@login_required
@admin_required
def admin():
    return render_template("admin.html", users=User.query.count(),
                           datasets=Dataset.query.count(), records=TransportRecord.query.count())

@app.get("/export/csv")
@login_required
def export_csv():
    uid = session["user_id"]
    rows = TransportRecord.query.join(Dataset).filter(Dataset.owner_id == uid).all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["route_id", "route_name", "stop_name", "latitude", "longitude",
                     "travel_date", "travel_hour", "passenger_count", "trip_count"])
    for row in rows:
        writer.writerow([row.route_id, row.route_name, row.stop_name, row.latitude, row.longitude,
                         row.travel_date, row.travel_hour, row.passenger_count, row.trip_count])
    memory_file = io.BytesIO(output.getvalue().encode("utf-8-sig"))
    memory_file.seek(0)
    return send_file(memory_file, mimetype="text/csv", as_attachment=True,
                     download_name="transitpulse_analytics.csv")

@app.errorhandler(413)
def file_too_large(_error):
    flash("File is too large. Maximum upload size is 10 MB.", "danger")
    return redirect(url_for("datasets"))

@app.errorhandler(500)
def internal_error(_error):
    db.session.rollback()
    app.logger.exception("Unhandled application error")
    return "Internal server error. Check the Render runtime logs for details.", 500

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
