from app.default_rules import DEFAULT_RULES
from scripts.seed_rules import seed_rules


def test_seeding_is_idempotent_and_preserves_moderator_changes(conn):
    assert seed_rules(conn) == len(DEFAULT_RULES)
    conn.execute(
        "UPDATE rules SET phrase=?, category=?, action=?, is_active=0 WHERE phrase=?",
        ("совершенно новая фраза", "Изменённая категория", "BLOCK", "глупый бот"),
    )
    conn.commit()
    assert seed_rules(conn) == 0
    rows = conn.execute("SELECT * FROM rules").fetchall()
    assert len(rows) == len(DEFAULT_RULES)
    changed = next(row for row in rows if row["phrase"] == "совершенно новая фраза")
    assert not any(row["phrase"] == "глупый бот" for row in rows)
    assert changed["category"] == "Изменённая категория"
    assert changed["action"] == "BLOCK"
    assert changed["is_active"] == 0


def test_seed_keeps_existing_custom_rules(conn):
    from app.repositories.rules import add_rule

    custom_id = add_rule(conn, "моя фраза", "Моя категория", "BLOCK", False)
    seed_rules(conn)
    seed_rules(conn)
    custom = conn.execute("SELECT * FROM rules WHERE id=?", (custom_id,)).fetchone()
    assert (custom["phrase"], custom["category"], custom["action"], custom["is_active"]) == (
        "моя фраза", "Моя категория", "BLOCK", 0,
    )


def test_new_app_seeds_dictionary_and_filters_without_manual_setup(db_path):
    from fastapi.testclient import TestClient
    from app.database import connect
    from app.main import create_app

    with TestClient(create_app(database_path=db_path)) as client:
        with connect(db_path) as connection:
            assert connection.execute("SELECT COUNT(*) FROM rules WHERE is_active=1").fetchone()[0] >= 300
        account = {"username": "alice", "password": "testpassword", "confirm": "testpassword"}
        assert client.post("/api/auth/register", json=account).status_code == 201
        assert client.post("/api/auth/login", json={"username": "alice", "password": "testpassword"}).status_code == 200
        response = client.post("/api/messages", json={"text": "Это сука"})
        assert response.status_code == 201
        assert response.json()["status"] == "MASK"
        assert response.json()["message"]["text"] == "Это ***"
        response = client.post("/api/messages", json={"text": "я тебя убью"})
        assert response.status_code == 422
        assert response.json()["status"] == "BLOCK"


def test_schema_initialization_alone_has_no_dictionary(conn):
    assert conn.execute("SELECT COUNT(*) FROM rules").fetchone()[0] == 0
