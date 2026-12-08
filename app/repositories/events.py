from app.utils import utc_now


def add_events(conn, user_id, result) -> None:
    """По одному событию на каждое сработавшее правило; итог — решение по сообщению."""
    now = utc_now()
    rows = [
        (now, user_id, item.rule_id, item.category, result.decision)
        for item in result.triggered
    ]
    conn.executemany(
        "INSERT INTO moderation_events (created_at, user_id, rule_id, category, result) "
        "VALUES (?, ?, ?, ?, ?)",
        rows,
    )


def select_events(conn, status, limit, offset) -> tuple[list[dict], int]:
    where, params = "", []
    if status is not None:
        where = " WHERE e.result = ?"
        params.append(status)
    total = conn.execute(
        "SELECT COUNT(*) FROM moderation_events e" + where, params
    ).fetchone()[0]
    rows = conn.execute(
        "SELECT e.id, e.created_at, u.username AS sender, e.category, e.result "
        "FROM moderation_events e JOIN users u ON u.id = e.user_id"
        + where + " ORDER BY e.id DESC LIMIT ? OFFSET ?",
        params + [limit, offset],
    ).fetchall()
    return [dict(r) for r in rows], total
