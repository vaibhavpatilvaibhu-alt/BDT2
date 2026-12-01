"""SQLAlchemy models. Kept at project root so app.py can import `from models ...`."""
from datetime import datetime, timezone
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

def utcnow():
    return datetime.now(timezone.utc).replace(tzinfo=None)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="user")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

class Dataset(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False)
    owner_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    record_count = db.Column(db.Integer, nullable=False, default=0)
    status = db.Column(db.String(30), nullable=False, default="Uploaded")
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    records = db.relationship("TransportRecord", backref="dataset", cascade="all, delete-orphan")

class TransportRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey("dataset.id"), nullable=False, index=True)
    route_id = db.Column(db.String(80), nullable=False, index=True)
    route_name = db.Column(db.String(120), nullable=False)
    stop_name = db.Column(db.String(120), nullable=False)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    travel_date = db.Column(db.String(20), nullable=False)
    travel_hour = db.Column(db.Integer, nullable=False)
    passenger_count = db.Column(db.Integer, nullable=False)
    trip_count = db.Column(db.Integer, nullable=False, default=1)

class AnalysisRun(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    dataset_id = db.Column(db.Integer, db.ForeignKey("dataset.id"), nullable=False, index=True)
    mapper_pairs = db.Column(db.Integer, nullable=False, default=0)
    reducer_groups = db.Column(db.Integer, nullable=False, default=0)
    duration_ms = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
