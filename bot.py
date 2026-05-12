"""LifeOS Telegram Bot — entry point."""

import asyncio
import datetime
import logging
import os
import pytz
from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler, MessageHandler, filters

asyncio.set_event_loop(asyncio.new_event_loop())

load_dotenv()

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(message)s",
    level=logging.INFO
)


async def send_daily_protocol(context):
    """Job: send protocol message at 8:30 AM every day."""
    from handlers import build_protocol_message
    chat_id = context.job.data
    msg = build_protocol_message()
    await context.bot.send_message(chat_id=chat_id, text=msg, parse_mode="Markdown")
    logging.info(f"Daily protocol sent to {chat_id}")


def main():
    from handlers import (
        start_handler, photo_handler, supplement_handler,
        workout_handler, goals_handler, review_handler,
        bloodtest_handler, protocol_handler,
        hair_agent_handler, therapy_agent_handler, goal_handler
    )

    token = os.getenv("TELEGRAM_TOKEN")
    if not token:
        raise ValueError("TELEGRAM_TOKEN not set in .env")
    if not os.getenv("ANTHROPIC_API_KEY"):
        raise ValueError("ANTHROPIC_API_KEY not set in .env")

    tz = pytz.timezone(os.getenv("TIMEZONE", "America/New_York"))
    send_time = datetime.time(hour=8, minute=30, tzinfo=tz)

    app = Application.builder().token(token).build()

    # Schedule daily protocol for all known chat IDs
    chat_id_file = os.path.join(os.path.dirname(__file__), "chat_id.txt")
    if os.path.exists(chat_id_file):
        with open(chat_id_file) as f:
            chat_id = int(f.read().strip())
        app.job_queue.run_daily(send_daily_protocol, time=send_time, data=chat_id, name="daily_protocol")
        logging.info(f"Daily protocol scheduled at 08:30 {tz} for chat {chat_id}")

    app.add_handler(CommandHandler("start", start_handler))
    app.add_handler(CommandHandler("supplement", supplement_handler))
    app.add_handler(CommandHandler("workout", workout_handler))
    app.add_handler(CommandHandler("goals", goals_handler))
    app.add_handler(CommandHandler("review", review_handler))
    app.add_handler(CommandHandler("bloodtest", bloodtest_handler))
    app.add_handler(CommandHandler("protocol", protocol_handler))
    app.add_handler(CommandHandler("hair", hair_agent_handler))
    app.add_handler(CommandHandler("therapy", therapy_agent_handler))
    app.add_handler(CommandHandler("goal", goal_handler))
    app.add_handler(MessageHandler(filters.PHOTO, photo_handler))

    logging.info("LifeOS bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
