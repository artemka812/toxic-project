from demo_setup import *
from app.errors import AuthError, PermissionDenied
from app.services.auth_service import authorize, login

conn = make_db()

token, role = login(conn, "alice", "secret1")
print(f"login(alice, верный пароль)   -> роль {role}, токен {token[:10]}… ({len(token)} симв.)")
for name, pwd in [("alice", "wrong"), ("nobody", "secret1")]:
    try:
        login(conn, name, pwd)
    except AuthError as exc:
        print(f"login({name}, {pwd!r:<9}) -> AuthError: {exc}")

print()
mod_token, _ = login(conn, "moderator", "modpass1")
checks = [("без токена", None, None),
          ("участник, общий чат", token, None),
          ("участник, журнал", token, "moderator"),
          ("модератор, журнал", mod_token, "moderator"),
          ("неизвестный токен", "abc", None)]
for title, tok, need in checks:
    try:
        user = authorize(conn, tok, need)
        print(f"authorize({title:<22}) -> доступ разрешён: {user['username']} ({user['role']})")
    except AuthError as exc:
        print(f"authorize({title:<22}) -> 401 AuthError: {exc}")
    except PermissionDenied as exc:
        print(f"authorize({title:<22}) -> 403 PermissionDenied: {exc}")

conn.execute("UPDATE sessions SET expires_at = '2000-01-01T00:00:00+00:00' WHERE token = ?", (token,))
conn.commit()
try:
    authorize(conn, token)
except AuthError as exc:
    print(f"authorize(просроченный сеанс)    -> 401 AuthError: {exc}")
print()
print("password_hash в БД:", conn.execute("SELECT password_hash FROM users WHERE id=1").fetchone()[0][:46] + "…")
