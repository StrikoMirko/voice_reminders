import os
import json
import logging
from functools import wraps
from telegram import Update
from telegram.ext import ContextTypes, CommandHandler, MessageHandler, CallbackQueryHandler, filters
from telegram.constants import ParseMode

import database as db
from transcriber import transcribe
from processor import process_transcription
from config import ALLOWED_USER_ID, AUDIO_CACHE_DIR

logger = logging.getLogger(__name__)

CATEGORY_EMOJI = {
    "idea": "💡", "reminder": "🔔", "task": "✅", "question": "❓",
    "curiosity": "🔍", "note": "📝", "reflection": "🪞", "goal": "🎯", "habit": "🔄",
}

ALL_CATEGORIES = list(CATEGORY_EMOJI.keys())


def auth(func):
    @wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        if ALLOWED_USER_ID and update.effective_user.id != ALLOWED_USER_ID:
            logger.warning(f"Unauthorized access attempt from user {update.effective_user.id}")
            return
        return await func(update, context)
    return wrapper


@auth
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.save_setting("user_chat_id", str(update.effective_chat.id))
    await update.message.reply_text(
        "🧠 *Brain Dump Bot*\n\n"
        "Send me a voice note and I'll transcribe it, extract every distinct thought, "
        "categorize them, and store them.\n\n"
        "*Commands:*\n"
        "/categories — overview of all your stored thoughts\n"
        "/list `<category>` — browse by category\n"
        "/search `<query>` — search everything\n"
        "/today — reminders & tasks due now\n"
        "/item `<id>` — view full item detail\n"
        "/done `<id>` — mark item complete\n\n"
        "*Categories:* idea, reminder, task, question, curiosity, note, reflection, goal, habit",
        parse_mode=ParseMode.MARKDOWN
    )


@auth
async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE):
    db.save_setting("user_chat_id", str(update.effective_chat.id))

    msg = await update.message.reply_text("🎙️ Received — transcribing...")

    voice = update.message.voice
    audio_path = os.path.join(AUDIO_CACHE_DIR, f"{voice.file_id}.ogg")

    try:
        tg_file = await context.bot.get_file(voice.file_id)
        await tg_file.download_to_drive(audio_path)

        transcription = transcribe(audio_path)
        preview = transcription[:180] + ("..." if len(transcription) > 180 else "")
        await msg.edit_text(
            f"🧠 Processing with Claude...\n\n_{preview}_",
            parse_mode=ParseMode.MARKDOWN
        )

        items, raw = process_transcription(transcription)
        dump_id = db.save_dump(voice.file_id, voice.duration, transcription, raw)
        db.save_items(dump_id, items)

        lines = [f"✅ *{len(items)} item{'s' if len(items) != 1 else ''} saved* from dump `#{dump_id}`\n"]
        for item in items:
            emoji = CATEGORY_EMOJI.get(item.get("category", "note"), "📝")
            lines.append(f"{emoji} *{item.get('title', '')}*  _{item.get('category', '')}_")
            if item.get("due_at"):
                lines.append(f"   ⏰ {item['due_at']}")
            if item.get("recurrence"):
                lines.append(f"   🔄 {item['recurrence']}")

        await msg.edit_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)

    except Exception as e:
        logger.exception("Error processing voice message")
        await msg.edit_text(f"❌ Error: {e}")
    finally:
        if os.path.exists(audio_path):
            os.remove(audio_path)


@auth
async def cmd_categories(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = db.get_category_counts()
    if not rows:
        await update.message.reply_text("No items yet. Send a voice note!")
        return

    total = sum(r["count"] for r in rows)
    lines = [f"🧠 *Brain Dump* — {total} items total\n"]
    for row in rows:
        emoji = CATEGORY_EMOJI.get(row["category"], "📝")
        bar = "▓" * min(row["count"], 15)
        lines.append(f"{emoji} `{row['category']:<12}` {bar} {row['count']}")

    lines.append(f"\n/list `<category>` to browse")
    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


@auth
async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        cats = "  ".join(f"`{c}`" for c in ALL_CATEGORIES)
        await update.message.reply_text(
            f"Usage: /list `<category>`\n\nCategories: {cats}",
            parse_mode=ParseMode.MARKDOWN
        )
        return

    category = context.args[0].lower()
    if category not in ALL_CATEGORIES:
        await update.message.reply_text(f"Unknown category. Use: {', '.join(ALL_CATEGORIES)}")
        return

    rows = db.get_items_by_category(category, limit=20)
    if not rows:
        await update.message.reply_text(f"No {category} items yet.")
        return

    emoji = CATEGORY_EMOJI.get(category, "📝")
    lines = [f"{emoji} *{category.capitalize()}s* ({len(rows)})\n"]
    for row in rows:
        lines.append(f"`#{row['id']}` *{row['title']}*")
        if row["content"] and row["content"].strip() != row["title"].strip():
            preview = row["content"][:100] + ("..." if len(row["content"]) > 100 else "")
            lines.append(f"   _{preview}_")
        if row["due_at"]:
            lines.append(f"   ⏰ {row['due_at']}")
        lines.append("")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


@auth
async def cmd_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("Usage: /search `<query>`", parse_mode=ParseMode.MARKDOWN)
        return

    query = " ".join(context.args)
    rows = db.search_items(query, limit=20)

    if not rows:
        await update.message.reply_text(f"No results for \"{query}\"")
        return

    lines = [f"🔍 *\"{query}\"* — {len(rows)} result{'s' if len(rows) != 1 else ''}\n"]
    for row in rows:
        emoji = CATEGORY_EMOJI.get(row["category"], "📝")
        lines.append(f"{emoji} `#{row['id']}` *{row['title']}*  _{row['category']}_")
        lines.append("")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


@auth
async def cmd_today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    rows = db.get_due_reminders()
    if not rows:
        await update.message.reply_text("🎉 Nothing due right now!")
        return

    lines = [f"📅 *Due Now* ({len(rows)})\n"]
    for row in rows:
        emoji = CATEGORY_EMOJI.get(row["category"], "🔔")
        lines.append(f"{emoji} `#{row['id']}` *{row['title']}*")
        if row["recurrence"]:
            lines.append(f"   🔄 {row['recurrence']}")
        lines.append(f"   /done {row['id']}")
        lines.append("")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


@auth
async def cmd_item(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /item `<id>`", parse_mode=ParseMode.MARKDOWN)
        return

    row = db.get_item(int(context.args[0]))
    if not row:
        await update.message.reply_text("Item not found.")
        return

    emoji = CATEGORY_EMOJI.get(row["category"], "📝")
    tags = json.loads(row["tags"] or "[]")
    lines = [
        f"{emoji} *{row['title']}*",
        f"_Category: {row['category']}_",
        f"_Created: {row['created_at']}_",
        "",
        row["content"] or "_No additional content_",
    ]
    if tags:
        lines.append(f"\n🏷️ {', '.join(tags)}")
    if row["due_at"]:
        lines.append(f"⏰ Due: {row['due_at']}")
    if row["recurrence"]:
        lines.append(f"🔄 Recurs: {row['recurrence']}")
    if row["is_active"]:
        lines.append(f"\n/done {row['id']} — mark complete")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.MARKDOWN)


@auth
async def cmd_done(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /done `<id>`", parse_mode=ParseMode.MARKDOWN)
        return

    item_id = int(context.args[0])
    row = db.get_item(item_id)
    if not row:
        await update.message.reply_text("Item not found.")
        return

    db.mark_item_done(item_id)
    await update.message.reply_text(f"✅ Done — `#{item_id}` {row['title']}", parse_mode=ParseMode.MARKDOWN)


@auth
async def cmd_stop(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /stop `<id>`", parse_mode=ParseMode.MARKDOWN)
        return

    item_id = int(context.args[0])
    row = db.get_item(item_id)
    if not row:
        await update.message.reply_text("Item not found.")
        return

    db.mark_item_done(item_id)
    await update.message.reply_text(f"🔕 Stopped — `#{item_id}` {row['title']}", parse_mode=ParseMode.MARKDOWN)


@auth
async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    from datetime import datetime, timedelta
    query = update.callback_query
    await query.answer()

    action, item_id = query.data.split(":")
    item_id = int(item_id)
    row = db.get_item(item_id)
    if not row:
        await query.edit_message_reply_markup(reply_markup=None)
        return

    if action == "stop":
        # Snooze 2 hours, reset ping count
        snooze_until = (datetime.now() + timedelta(hours=2)).isoformat()
        conn = db.get_conn()
        conn.execute(
            "UPDATE items SET next_due = ?, ping_count = 0 WHERE id = ?",
            (snooze_until, item_id)
        )
        conn.commit()
        conn.close()
        await query.edit_message_text(
            f"🔕 Snoozed 2h — *{row['title']}*",
            parse_mode=ParseMode.MARKDOWN
        )
    else:
        db.mark_item_done(item_id)
        await query.edit_message_text(
            f"✅ Done — *{row['title']}*",
            parse_mode=ParseMode.MARKDOWN
        )


async def cmd_myid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    await update.message.reply_text(
        f"Your Telegram user ID: `{uid}`\n\nPut this in your `.env` as `ALLOWED_USER_ID={uid}`",
        parse_mode=ParseMode.MARKDOWN
    )


def register_handlers(app):
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("categories", cmd_categories))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("search", cmd_search))
    app.add_handler(CommandHandler("today", cmd_today))
    app.add_handler(CommandHandler("item", cmd_item))
    app.add_handler(CommandHandler("done", cmd_done))
    app.add_handler(CommandHandler("stop", cmd_stop))
    app.add_handler(CallbackQueryHandler(handle_callback))
    app.add_handler(CommandHandler("myid", cmd_myid))
    app.add_handler(MessageHandler(filters.VOICE, handle_voice))
