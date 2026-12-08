import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.database import connect, init_db
from app.repositories import rules as rules_repo
from app.services.auth_service import register_user


def make_db():
    """БД в памяти: пользователи alice, bob, moderator и три правила из постановочной части."""
    conn = connect(":memory:")
    init_db(conn)
    register_user(conn, "alice", "secret1", "secret1")
    register_user(conn, "bob", "secret2", "secret2")
    register_user(conn, "moderator", "modpass1", "modpass1", role="moderator")
    rules_repo.add_rule(conn, "дурацкий", "оскорбление", "MASK")
    rules_repo.add_rule(conn, "глупый бот", "оскорбление", "MASK")
    rules_repo.add_rule(conn, "проваливай отсюда", "угроза", "BLOCK")
    return conn
