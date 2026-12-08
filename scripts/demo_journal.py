from demo_setup import *
from app.errors import InputError
from app.services import message_service
from app.services.moderation_service import get_journal

conn = make_db()
for uid, text in [(1, "Привет!"), (1, "Это ДУРАЦКИЙ вариант."), (2, "Это глупый бот!"),
                  (2, "Дурацкий ответ. Проваливай отсюда!"), (1, "Проваливай отсюда!")]:
    message_service.send_message(conn, uid, text)

def show(title, **kw):
    page = get_journal(conn, **kw)
    print(f"{title}: всего {page['total']}, на странице {len(page['items'])}")
    for e in page["items"]:
        print(f"  #{e['id']}  {e['created_at'][11:19]}  {e['sender']:<6} {e['category']:<12} {e['result']}")

show("Без фильтра")
show("status=BLOCK", status="BLOCK")
show("status=MASK, limit=1, offset=1", status="MASK", limit=1, offset=1)
try:
    get_journal(conn, status="DELETE")
except InputError as exc:
    print("status=DELETE: InputError:", exc)
