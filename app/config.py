import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.environ.get("TOXIC_CHAT_DB", BASE_DIR / "data" / "chat.db"))

MIN_MESSAGE_LEN = 1
MAX_MESSAGE_LEN = 500
MASK_TOKEN = "***"
SESSION_TTL_HOURS = 12
MAX_PAGE_SIZE = 200
