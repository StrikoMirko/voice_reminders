import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY")
_raw_user_id = os.getenv("ALLOWED_USER_ID", "0")
try:
    ALLOWED_USER_ID = int(_raw_user_id)
except ValueError:
    print(f"WARNING: ALLOWED_USER_ID '{_raw_user_id}' is not a numeric ID — auth disabled. Send /start to the bot to see your ID.")
    ALLOWED_USER_ID = 0

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "small")
WHISPER_LANGUAGE = os.getenv("WHISPER_LANGUAGE", None)
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-opus-4-6")
DB_PATH = os.getenv("DB_PATH", "data/brain.db")
AUDIO_CACHE_DIR = os.getenv("AUDIO_CACHE_DIR", "audio_cache")
LOG_DIR = os.getenv("LOG_DIR", "logs")
