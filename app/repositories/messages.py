from app.utils import utc_now


def add_message(conn, user_id, text, is_filtered) -> int:
    cur = conn.execute(
        "INSERT INTO messages (user_id, text, is_filtered, created_at) VALUES (?, ?, ?, ?)",
        (user_id, text, int(is_filtered), utc_now()),
    )
    return cur.lastrowid


def get_message(conn, message_id) -> dict:
    row = conn.execute(
        "SELECT m.id, u.username AS author, m.text, m.is_filtered, m.created_at "
        "FROM messages m JOIN users u ON u.id = m.user_id WHERE m.id = ?",
        (message_id,),
    ).fetchone()
    return dict(row)


def last_messages(conn, limit=50) -> list[dict]:
    rows = conn.execute(
        "SELECT m.id, u.username AS author, m.text, m.is_filtered, m.created_at "
        "FROM messages m JOIN users u ON u.id = m.user_id ORDER BY m.id DESC LIMIT ?",
        (limit,),
    ).fetchall()
    return [dict(r) for r in reversed(rows)]
