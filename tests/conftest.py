import pytest
from fastapi.testclient import TestClient

from app.database import connect, init_db
from app.services.auth_service import register_user


@pytest.fixture(autouse=True)
def disable_real_ai_requests(monkeypatch):
    """Локальный ключ никогда не используется при автоматических тестах."""
    monkeypatch.setenv("TOXIC_CHAT_AI_ENABLED", "0")


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "chat.db"


@pytest.fixture
def conn(db_path):
    connection = connect(db_path)
    init_db(connection)
    yield connection
    connection.close()


@pytest.fixture
def user_id(conn):
    return register_user(conn, "alice", "testpassword", "testpassword")


@pytest.fixture
def client(db_path):
    from app.main import create_app

    with TestClient(create_app(database_path=db_path)) as browser:
        # Isolate API scenarios from the shipped dictionary in this temporary DB.
        # Keep rows and seed metadata so restarting the app preserves this choice.
        with connect(db_path) as connection:
            connection.execute("UPDATE rules SET is_active=0")
        yield browser


@pytest.fixture
def member(client):
    response = client.post("/api/auth/register", json={
        "username": "alice", "password": "testpassword", "confirm": "testpassword",
    })
    assert response.status_code in (200, 201), response.text
    response = client.post("/api/auth/login", json={
        "username": "alice", "password": "testpassword",
    })
    assert response.status_code == 200, response.text
    return client


@pytest.fixture
def moderator(client, db_path):
    with connect(db_path) as connection:
        register_user(connection, "moderator", "testpassword", "testpassword", role="moderator")
    response = client.post("/api/auth/login", json={
        "username": "moderator", "password": "testpassword",
    })
    assert response.status_code == 200, response.text
    return client
