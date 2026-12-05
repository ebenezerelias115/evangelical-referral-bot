
import os
import logging
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ChatMemberHandler,
    ContextTypes
)

TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = os.environ["CHANNEL_ID"]
ADMIN_ID = int(os.environ["ADMIN_ID"])

logging.basicConfig(level=logging.INFO)

referrals = {}
users = set()

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    users.add(user.id)

    if context.args:
        try:
            referrer = int(context.args[0])
            if referrer != user.id:
                context.bot_data.setdefault(
                    "pending", {}
                )[user.id] = referrer
        except ValueError:
            pass

    link = await context.bot.create_chat_invite_link(
        chat_id=CHANNEL_ID,
        name=f"Referral {user.id}",
        creates_join_request=False
    )

    await update.message.reply_text(
        "Welcome to Evangelical Christians Evangelism "
        "and Discipleship Ministry!\n\n"
        f"Your personal invitation link:\n{link.invite_link}\n\n"
        "Use /stats to see your invitations.\n"
        "Use /top to see the leaderboard."
    )

async def member_update(update: Update, context: ContextTypes.DEFAULT_TYPE):
    result = update.chat_member
    if not result:
        return

    old = result.old_chat_member.status
    new = result.new_chat_member.status

    if old in ("left", "kicked") and new in ("member", "administrator"):
        user_id = result.new_chat_member.user.id
        pending = context.bot_data.setdefault("pending", {})
        referrer = pending.pop(user_id, None)

        if referrer and referrer != user_id:
            referrals[referrer] = referrals.get(referrer, 0) + 1

async def stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    uid = update.effective_user.id
    count = referrals.get(uid, 0)
    await update.message.reply_text(
        f"Your successful invitations: {count}"
    )

async def top(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ranking = sorted(
        referrals.items(),
        key=lambda item: item[1],
        reverse=True
    )[:10]

    if not ranking:
        await update.message.reply_text("No referrals recorded yet.")
        return

    message = "🏆 TOP REFERRERS\n\n"
    for rank, (uid, count) in enumerate(ranking, 1):
        message += f"{rank}. User {uid}: {count}\n"

    await update.message.reply_text(message)

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return

    ranking = sorted(
        referrals.items(),
        key=lambda item: item[1],
        reverse=True
    )

    message = "ADMIN REFERRAL REPORT\n\n"
    for rank, (uid, count) in enumerate(ranking, 1):
        message += f"{rank}. {uid}: {count}\n"

    await update.message.reply_text(
        message if ranking else "No referrals recorded yet."
    )

def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("stats", stats))
    app.add_handler(CommandHandler("top", top))
    app.add_handler(CommandHandler("admin", admin))
    app.add_handler(
        ChatMemberHandler(member_update, ChatMemberHandler.CHAT_MEMBER)
    )

    app.run_polling(
        allowed_updates=["message", "chat_member"]
    )

if __name__ == "__main__":
    main()