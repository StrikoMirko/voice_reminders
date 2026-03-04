import asyncio
import logging
from datetime import datetime, timedelta
from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from database import get_due_reminders, mark_reminder_sent, get_setting

logger = logging.getLogger(__name__)

CATEGORY_EMOJI = {
    "idea": "💡", "reminder": "🔔", "task": "✅", "question": "❓",
    "curiosity": "🔍", "note": "📝", "reflection": "🪞", "goal": "🎯", "habit": "🔄",
}


def calculate_next_due(recurrence: str):
    now = datetime.now()
    mapping = {
        "daily": timedelta(days=1),
        "weekly": timedelta(weeks=1),
        "monthly": timedelta(days=30),
        "yearly": timedelta(days=365),
    }
    delta = mapping.get(recurrence)
    return (now + delta).isoformat() if delta else None


PING_INTERVAL_MINUTES = 10
PING_INTERVAL_SECONDS = PING_INTERVAL_MINUTES * 60


async def check_reminders(bot):
    logger.debug("Scheduler tick — checking reminders")
    due = get_due_reminders()
    if not due:
        return

    chat_id = get_setting("user_chat_id")
    if not chat_id:
        logger.warning("No user_chat_id set — cannot send reminders. Send /start to the bot first.")
        return

    for item in due:
        ping_count = item["ping_count"] or 0
        max_pings = item["max_pings"] or 5
        emoji = CATEGORY_EMOJI.get(item["category"], "🔔")

        ping_num = ping_count + 1
        ping_label = f"ping {ping_num}/{max_pings}" if max_pings > 1 else ""

        lines = [f"{emoji} *Reminder* `#{item['id']}`  _{ping_label}_", f"*{item['title']}*"]
        if item["content"] and item["content"].strip() != item["title"].strip():
            lines.append(f"\n{item['content']}")
        if item["recurrence"]:
            lines.append(f"\n_Recurs: {item['recurrence']}_")

        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton("🔕 Snooze 2h", callback_data=f"stop:{item['id']}"),
            InlineKeyboardButton("✅ Done", callback_data=f"done:{item['id']}"),
        ]])

        try:
            await bot.send_message(
                chat_id=int(chat_id),
                text="\n".join(lines),
                parse_mode="Markdown",
                reply_markup=keyboard
            )

            if ping_num >= max_pings:
                # All pings used up
                if item["recurrence"]:
                    # Recurring: reset ping count and schedule next recurrence
                    next_due = calculate_next_due(item["recurrence"])
                    mark_reminder_sent(item["id"], next_due, deactivate=False)
                    # Reset ping_count to 0 for next recurrence
                    conn = __import__('database').get_conn()
                    conn.execute("UPDATE items SET ping_count = 0 WHERE id = ?", (item["id"],))
                    conn.commit()
                    conn.close()
                else:
                    # One-time: deactivate after max pings
                    mark_reminder_sent(item["id"], None, deactivate=True)
                    await bot.send_message(
                        chat_id=int(chat_id),
                        text=f"⏹️ Reminder `#{item['id']}` silenced after {max_pings} pings.",
                        parse_mode="Markdown"
                    )
            else:
                # Schedule next ping in 10 minutes
                next_ping = (datetime.now() + timedelta(minutes=PING_INTERVAL_MINUTES)).isoformat()
                mark_reminder_sent(item["id"], next_ping)

            logger.info(f"Sent reminder #{item['id']} (ping {ping_num}/{max_pings}): {item['title']}")
        except Exception as e:
            logger.error(f"Failed to send reminder #{item['id']}: {e}")


async def reminder_loop(bot):
    logger.info("Reminder loop started (checks every minute)")
    while True:
        await asyncio.sleep(60)
        try:
            await check_reminders(bot)
        except Exception as e:
            logger.error(f"Reminder loop error: {e}")


def start_scheduler(bot):
    task = asyncio.ensure_future(reminder_loop(bot))
    logger.info("Reminder scheduler started")
    return task
