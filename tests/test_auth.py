import asyncio

from app.main import app
from fastapi.testclient import TestClient
import pytest

from app.services.scheduler import running_tasks, shutdown_monitors

client = TestClient(app)

def test_happy_path():
    email = "mirik@gmail.com"
    password = "424352436256224"

    response = client.post("/auth/register", json = {"email": email, "password": password})
    data = response.json()

    assert response.status_code == 201
    assert data["email"] == email
    assert "id" in data
    assert data["is_active"] is True
    assert "created_at" in data

    assert "password" not in data
    assert "password_hash" not in data

def test_duplicate_email():
    email = "mirik@gmail.com"
    password = "424352436256224"

    response = client.post("/auth/register", json = {"email": email, "password": password})
    data = response.json()

    response2 = client.post("/auth/register", json = {"email": email, "password": password})
    data2 = response.json()

    assert response.status_code == 201
    assert response2.status_code == 409

def test_invalid_registration():
    email = "mirik@gmail.com"
    password = "42435"

    response = client.post("/auth/register", json = {"email": email, "password": password})
    assert response.status_code == 422

def test_login_and_current_user():
    credentials = {"email": "auth-check@example.com", "password": "TestPassword123!"}
    assert client.post("/auth/register", json=credentials).status_code == 201
    assert client.get("/auth/me").status_code == 401
    assert client.post("/auth/login", json={**credentials, "password": "wrong"}).status_code == 401

    response = client.post("/auth/login", json=credentials)
    assert response.status_code == 200
    token = response.json()["access_token"]
    response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["email"] == credentials["email"]


def test_monitor_ownership_isolation(monkeypatch):
    # No real network checks or background scheduler in this test.
    monkeypatch.setattr("app.main.start_monitor", lambda *args, **kwargs: None)

    def register_and_login(email):
        credentials = {"email": email, "password": "TestPassword123!"}
        assert client.post("/auth/register", json=credentials).status_code == 201
        response = client.post("/auth/login", json=credentials)
        assert response.status_code == 200
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    owner = register_and_login("owner-test@example.com")
    other = register_and_login("other-user@example.com")

    response = client.post(
        "/monitors",
        json={"name": "Private monitor", "url": "https://github.com", "interval_seconds": 60},
        headers=owner,
    )
    assert response.status_code == 201
    monitor_id = response.json()["id"]

    assert client.get(f"/monitors/{monitor_id}", headers=owner).status_code == 200
    assert client.get("/monitors", headers=other).json() == []
    assert client.get(f"/monitors/{monitor_id}", headers=other).status_code == 404
    assert client.delete(f"/monitors/{monitor_id}", headers=other).status_code == 404
    assert client.get("/monitors").status_code == 401
