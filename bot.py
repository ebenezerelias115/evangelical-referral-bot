import os
import logging
import asyncio

from supabase import create_client
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ChatMemberHandler,
    ContextTypes,
)

# ==================================================
# CONFIGURATION
# ==================================================

TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
ADMIN_ID = int(os.environ["ADMIN_ID"])

SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]

RENDER_URL = os.environ["RENDER_EXTERNAL_URL"].rstrip("/")
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]

PORT = int(os.environ.get("PORT", "10000"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

db = create_client(SUPABASE_URL, SUPABASE_KEY)


# ==================================================
# DATABASE FUNCTIONS
# ==================================================

def save_invite(link, owner_id):
    return db.table("invite_links").upsert({
        "link": link,
        "owner_id": owner_id
    }).execute()


def get_referral_count(user_id):
    result = db.table("referrals").select(
        "referred_id",
        count="exact"
    ).eq(
        "referrer_id", user_id
    ).execute()

    return result.count or 0


def get_ranking():
    result = db.table("referrals").select(
        "referrer_id"
    ).execute()

    counts = {}

    for row in result.data:
        uid = row["referrer_id"]
        counts[uid] = counts.get(uid, 0) + 1

    return sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0])
    )


# ==================================================
# START COMMAND
# ==================================================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user = update.effective_user

    link = await context.bot.create_chat_invite_link(
        chat_id=CHANNEL_ID,
        name=f"Referral {user.id}"
    )

    save_invite(link.invite_link, user.id)

    await update.message.reply_text(
        "Welcome to Evangelical Christians Evangelism "
        "and Discipleship Ministry!\n\n"
        "Your personal invitation link:\n\n"
        f"{link.invite_link}\n\n"
        "Available commands:\n"
        "/stats - Check your invitation count\n"
        "/top - View the top 10 inviters"
    )


# ==================================================
# TRACK NEW MEMBERS
# ==================================================

async def member_update(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    event = update.chat_member

    if not event:
        return

    # Confirm that this update comes from our channel.
    if event.chat.type != "channel":
        return

    if CHANNEL_ID.startswith("@"):
        if (
            not event.chat.username
            or event.chat.username.casefold()
            != CHANNEL_ID.lstrip("@").casefold()
        ):
            return
    else:
        if str(event.chat.id) != CHANNEL_ID:
            return

    old_status = event.old_chat_member.status
    new_status = event.new_chat_member.status

    # Only count new members joining the channel.
    if old_status not in ("left", "kicked"):
        return

    if new_status not in ("member", "administrator"):
        return

    # Only count people joining through tracked links.
    if not event.invite_link:
        return

    referred_id = event.new_chat_member.user.id

    result = db.table("invite_links").select(
        "owner_id"
    ).eq(
        "link",
        event.invite_link.invite_link
    ).execute()

    if not result.data:
        logger.info("Untracked invitation link used.")
        return

    referrer_id = result.data[0]["owner_id"]

    # Prevent self-referrals.
    if referrer_id == referred_id:
        return

    # Prevent counting the same person twice.
    existing = db.table("referrals").select(
        "referred_id"
    ).eq(
        "referred_id", referred_id
    ).execute()

    if existing.data:
        return

    db.table("referrals").insert({
        "referred_id": referred_id,
        "referrer_id": referrer_id
    }).execute()

    logger.info(
        "Referral recorded: %s invited %s",
        referrer_id,
        referred_id
    )


# ==================================================
# PERSONAL STATISTICS
# ==================================================

async def stats(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    user_id = update.effective_user.id

    count = get_referral_count(user_id)

    await update.message.reply_text(
        f"Your successful invitations: {count}"
    )


# ==================================================
# TOP 10 LEADERBOARD
# ==================================================

async def top(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    ranking = get_ranking()[:10]

    if not ranking:
        await update.message.reply_text(
            "No referrals recorded yet."
        )
        return

    message = "🏆 TOP 10 REFERRERS\n\n"

    for rank, (user_id, count) in enumerate(ranking, 1):
        message += (
            f"{rank}. User {user_id}: "
            f"{count} invitations\n"
        )

    await update.message.reply_text(message)


# ==================================================
# ADMIN REPORT
# ==================================================

async def admin_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text(
            "Administrator only."
        )
        return

    ranking = get_ranking()

    if not ranking:
        await update.message.reply_text(
            "No referrals recorded yet."
        )
        return

    message = "📊 ADMIN REFERRAL REPORT\n\n"

    for rank, (user_id, count) in enumerate(ranking, 1):
        message += (
            f"{rank}. User {user_id}: "
            f"{count} invitations\n"
        )

    await update.message.reply_text(message)


# ==================================================
# ERROR HANDLER
# ==================================================

async def error_handler(
    update: object,
    context: ContextTypes.DEFAULT_TYPE
):

    logger.error(
        "An error occurred:",
        exc_info=context.error
    )


# ==================================================
# APPLICATION STARTUP
# ==================================================

def main():

    # FIX: Create and set an event loop before
    # python-telegram-bot starts its webhook.
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    app = Application.builder().token(TOKEN).build()

    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CommandHandler("stats", stats)
    )

    app.add_handler(
        CommandHandler("top", top)
    )

    app.add_handler(
        CommandHandler("admin", admin_report)
    )

    app.add_handler(
        ChatMemberHandler(
            member_update,
            ChatMemberHandler.CHAT_MEMBER
        )
    )

    app.add_error_handler(error_handler)

    logger.info("Starting Evangelical Referral Bot...")

    app.run_webhook(
        listen="0.0.0.0",
        port=PORT,
        url_path="telegram",
        webhook_url=f"{RENDER_URL}/telegram",
        secret_token=WEBHOOK_SECRET,
        allowed_updates=["message", "chat_member"]
    )


if __name__ == "__main__":
    main()