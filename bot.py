import os
import logging
from supabase import create_client
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ChatMemberHandler,
    ContextTypes,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]
RENDER_URL = os.environ["RENDER_EXTERNAL_URL"]
WEBHOOK_SECRET = os.environ["WEBHOOK_SECRET"]

db = create_client(SUPABASE_URL, SUPABASE_KEY)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user

    link = await context.bot.create_chat_invite_link(
        chat_id=CHANNEL_ID,
        name=f"Referral {user.id}"
    )

    db.table("invite_links").upsert({
        "link": link.invite_link,
        "owner_id": user.id
    }).execute()

    await update.message.reply_text(
        "Welcome to Evangelical Christians Evangelism "
        "and Discipleship Ministry!\n\n"
        "Your personal invitation link:\n"
        f"{link.invite_link}\n\n"
        "Use /stats to check your invitations.\n"
        "Use /top to see the leaderboard."
    )


async def member_update(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    event = update.chat_member

    if not event:
        return

    if (
    event.chat.type != "channel"
    or event.chat.username != CHANNEL_ID.lstrip("@")
):
    return

    old = event.old_chat_member.status
    new = event.new_chat_member.status

    if old not in ("left", "kicked"):
        return

    if new not in ("member", "administrator"):
        return

    if not event.invite_link:
        return

    referred_id = event.new_chat_member.user.id

    if referred_id == event.from_user.id:
        pass

    result = db.table("invite_links").select(
        "owner_id"
    ).eq(
        "link", event.invite_link.invite_link
    ).execute()

    if not result.data:
        return

    referrer_id = result.data[0]["owner_id"]

    if referrer_id == referred_id:
        return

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

    logger.info("Recorded referral for user %s", referrer_id)


async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id

    result = db.table("referrals").select(
        "referred_id", count="exact"
    ).eq("referrer_id", uid).execute()

    await update.message.reply_text(
        f"Your successful invitations: {result.count or 0}"
    )


async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = db.table("referrals").select(
        "referrer_id"
    ).execute()

    counts = {}

    for row in result.data:
        uid = row["referrer_id"]
        counts[uid] = counts.get(uid, 0) + 1

    ranking = sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0])
    )[:10]

    if not ranking:
        await update.message.reply_text(
            "No referrals recorded yet."
        )
        return

    message = "🏆 TOP 10 REFERRERS\n\n"

    for rank, (uid, count) in enumerate(ranking, 1):
        message += f"{rank}. User {uid}: {count}\n"

    await update.message.reply_text(message)


async def admin_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if update.effective_user.id != ADMIN_ID:
        await update.message.reply_text("Administrator only.")
        return

    result = db.table("referrals").select(
        "referrer_id"
    ).execute()

    counts = {}

    for row in result.data:
        uid = row["referrer_id"]
        counts[uid] = counts.get(uid, 0) + 1

    ranking = sorted(
        counts.items(),
        key=lambda item: (-item[1], item[0])
    )

    if not ranking:
        await update.message.reply_text(
            "No referrals recorded yet."
        )
        return

    message = "ADMIN REFERRAL LEADERBOARD\n\n"

    for rank, (uid, count) in enumerate(ranking, 1):
        message += f"{rank}. {uid}: {count} invitations\n"

    await update.message.reply_text(message)


def main():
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

    port = int(os.environ.get("PORT", "10000"))

    app.run_webhook(
        listen="0.0.0.0",
        port=port,
        url_path="telegram",
        webhook_url=f"{RENDER_URL}/telegram",
        secret_token=WEBHOOK_SECRET,
        allowed_updates=["message", "chat_member"]
    )


if __name__ == "__main__":
    main()