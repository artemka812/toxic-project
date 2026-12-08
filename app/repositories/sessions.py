def create_session(conn, token, user_id, created_at, expires_at) -> None:
    conn.execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (token, user_id, created_at, expires_at),
    )
    conn.commit()


def find_valid_session(conn, token, now):
    return conn.execute(
        "SELECT token, user_id FROM sessions WHERE token = ? AND expires_at > ?",
        (token, now),
    ).fetchone()


def delete_session(conn, token) -> None:
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    conn.commit()
