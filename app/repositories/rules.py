from app.models import Rule


def get_active_rules(conn) -> list[Rule]:
    rows = conn.execute(
        "SELECT id, phrase, category, action, is_active FROM rules WHERE is_active = 1"
    ).fetchall()
    return [Rule(r["id"], r["phrase"], r["category"], r["action"], True) for r in rows]


def add_rule(conn, phrase, category, action, is_active=True) -> int:
    cur = conn.execute(
        "INSERT INTO rules (phrase, category, action, is_active) VALUES (?, ?, ?, ?)",
        (phrase, category, action, int(is_active)),
    )
    conn.commit()
    return cur.lastrowid


def set_active(conn, rule_id, is_active) -> None:
    conn.execute("UPDATE rules SET is_active = ? WHERE id = ?", (int(is_active), rule_id))
    conn.commit()


def get_rule(conn, rule_id):
    row = conn.execute("SELECT * FROM rules WHERE id = ?", (rule_id,)).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["is_active"] = bool(item["is_active"])
    return item


def all_rules(conn) -> list[dict]:
    rows = conn.execute("SELECT * FROM rules ORDER BY id DESC").fetchall()
    return [dict(row, is_active=bool(row["is_active"])) for row in rows]


def update_rule(conn, rule_id, phrase, category, action, is_active) -> None:
    conn.execute(
        "UPDATE rules SET phrase = ?, category = ?, action = ?, is_active = ? WHERE id = ?",
        (phrase, category, action, int(is_active), rule_id),
    )
    conn.commit()
