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