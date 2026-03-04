import logging
import os
from telegram.ext import Application
from config import TELEGRAM_BOT_TOKEN, LOG_DIR, AUDIO_CACHE_DIR
import database as db
from bot import register_handlers
from scheduler import start_scheduler


def setup_logging():
    os.makedirs(LOG_DIR, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(os.path.join(LOG_DIR, "bot.log")),
            logging.StreamHandler(),
        ]
    )
    # Quieten noisy libraries
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("telegram").setLevel(logging.WARNING)
    logging.getLogger("apscheduler").setLevel(logging.WARNING)


async def post_init(app: Application):
    app.bot_data["scheduler"] = start_scheduler(app.bot)


def main():
    setup_logging()
    logger = logging.getLogger(__name__)

    os.makedirs(AUDIO_CACHE_DIR, exist_ok=True)
    os.makedirs("data", exist_ok=True)
    db.init_db()

    if not TELEGRAM_BOT_TOKEN:
        logger.error("TELEGRAM_BOT_TOKEN not set in .env")
        return

    app = (
        Application.builder()
        .token(TELEGRAM_BOT_TOKEN)
        .post_init(post_init)
        .build()
    )
    register_handlers(app)

    logger.info("Brain Dump Bot starting...")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
