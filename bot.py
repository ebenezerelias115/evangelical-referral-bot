
import os
import sqlite3
import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ChatMemberHandler,
    ContextTypes,
)

TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
ADMIN_ID = int(os.environ["ADMIN_ID"])

DB = "referrals.db"

logging.basicConfig(level=logging.INFO)


def connect():
    return sqlite3.connect(DB)


def initialize_db():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS invite_links (
                link TEXT PRIMARY KEY,
                owner_id INTEGER NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS referrals (
                referred_id INTEGER PRIMARY KEY,
                referrer_id INTEGER NOT NULL
            )
        """)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    link = await context.bot.create_chat_invite_link(
        chat_id=CHANNEL_ID,
        name=f"Referral {user.id}"
    )

    with connect() as db:
        db.execute(
            "INSERT OR IGNORE INTO invite_links VALUES (?, ?)",
            (link.invite_link, user.id)
        )

    await update.message.reply_text(
        "Welcome to Evangelical Christians Evangelism "
        "and Discipleship Ministry!\n\n"
        "Your personal invitation link:\n"
        f"{link.invite_link}\n\n"
        "Commands:\n"
        "/stats - Your invitation count\n"
        "/top - Top 10 inviters"
    )


async def member_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    event = update.chat_member

    if not event or str(event.chat.id) != CHANNEL_ID:
        return

    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status

    if old_status not in ("left", "kicked"):
        return

    if new_status not in ("member", "administrator"):
        return

    invite = event.invite_link

    if not invite:
        return

    referred_id = event.new_chat_member.user.id

    with connect() as db:
        result = db.execute(
            "SELECT owner_id FROM invite_links WHERE link = ?",
            (invite.invite_link,)
        ).fetchone()

        if not result:
            return

        referrer_id = result[0]

        if referrer_id == referred_id:
            return

        db.execute(
            "INSERT OR IGNORE INTO referrals VALUES (?, ?)",
            (referred_id, referrer_id)
        )


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    with connect() as db:
        result = db.execute(
            "SELECT COUNT(*) FROM referrals WHERE referrer_id = ?",
            (uid,)
        ).fetchone()

    await update.message.reply_text(
        f"Your successful invitations: {result[0]}"
    )


async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    with connect() as db:
        ranking = db.execute("""
            SELECT referrer_id, COUNT(*) AS total
            FROM referrals
            GROUP BY referrer_id
            ORDER BY total DESC, referrer_id ASC
            LIMIT 10
        """).fetchall()

    if not ranking:
        await update.message.reply_text("No referrals recorded yet.")
        return

    message = "🏆 TOP 10 REFERRERS\n\n"

    for rank, (uid, count) in enumerate(ranking, 1):
        message += f"{rank}. User {uid}: {count} invitations\n"

    await update.message.reply_text(message)


async def admin_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("Administrator only.")
        return

    with connect() as db:
        ranking = db.execute("""
            SELECT referrer_id, COUNT(*) AS total
            FROM referrals
            GROUP BY referrer_id
            ORDER BY total DESC, referrer_id ASC
        """).fetchall()

    if not ranking:
        await update.message.reply_text("No referrals recorded yet.")
        return

    message = "ADMIN REFERRAL LEADERBOARD\n\n"

    for rank, (uid, count) in enumerate(ranking, 1):
        message += f"{rank}. {uid}: {count} invitations\n"

    await update.message.reply_text(message)


def main():
    initialize_db()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("top", top))
    app.add_handler(CommandHandler("admin", admin_report))

    app.add_handler(
        ChatMemberHandler(
            member_update,
            ChatMemberHandler.CHAT_MEMBER
        )
    )

    app.run_polling(
        allowed_updates=["message", "chat_member"]
    )


if __name__ == "__main__":
    main()
