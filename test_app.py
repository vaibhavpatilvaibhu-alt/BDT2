import os
import tempfile
import pytest

# Set a temporary SQLite database before importing the Flask app.
_db_fd, _db_path = tempfile.mkstemp(suffix=".db")
os.environ["DATABASE_URL"] = "sqlite:///" + _db_path
os.environ["SECRET_KEY"] = "test-secret-key"
from app import app, db

@pytest.fixture()
def client():
    app.config.update(TESTING=True)
    with app.app_context():
        db.drop_all()
        db.create_all()
    with app.test_client() as client:
        yield client
    with app.app_context():
        db.session.remove()
        db.drop_all()
    try: os.unlink(_db_path)
    except OSError: pass

def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json["status"] == "ok"

def test_home_and_register(client):
    assert client.get("/").status_code == 200
    response = client.post("/register", data={"name":"Test User", "email":"test@example.com", "password":"strong-pass-123"}, follow_redirects=True)
    assert response.status_code == 200
    assert b"Registration successful" in response.data

def test_login_and_dashboard(client):
    client.post("/register", data={"name":"Test User", "email":"test@example.com", "password":"strong-pass-123"})
    response = client.post("/login", data={"email":"test@example.com", "password":"strong-pass-123"}, follow_redirects=True)
    assert response.status_code == 200
    assert b"Records analyzed" in response.data
