"""Telegram command and message handlers."""

import base64
import re
import anthropic
import os
from telegram import Update
from telegram.ext import ContextTypes
import vault

client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))

FOOD_PROMPT = """Analyze this image and identify food or a supplement bottle/label.

Respond in exactly this format (no extra text):
ITEM: [name of food or supplement]
PORTION: [estimated portion size, or N/A for supplements]
NUTRIENTS: [list key hair-health nutrients with amounts: biotin, zinc, iron, vitamin D, protein, selenium, omega-3. Say "trace" or "none" if not present]
HAIR_RATING: [one of: ✅ Beneficial / ⚠️ Neutral / ❌ Harmful] — [one-line reason]
TIP: [one practical sentence about this item and hair loss]

If this is not food or a supplement, respond with: NOT_FOOD"""

SUPPLEMENT_PROMPT = """You are a hair loss and nutrition expert.
The user is taking: {name} at dose {dose}.
Give a brief (3 sentences max) assessment of:
1. Whether this helps with hair loss
2. Key benefit or caution
3. Best time to take it"""

BLOOD_TEST_PROMPT = """You are a medical data analyst. This image contains a blood test result.

Extract ALL markers you can see and respond in exactly this format:

DATE: [test date or "unknown"]
LAB: [lab name or "unknown"]

MARKERS:
[marker name]: [value] [unit] — [status: normal/low/high] — [one-line clinical note, flag anything relevant to hair loss, energy, hormones, or nutrient deficiency]

HAIR_RELEVANT:
List only markers directly relevant to hair loss with their values and what they mean.

SUMMARY:
2-3 sentence overall health summary from these results.

RECOMMENDATIONS:
Up to 3 actionable recommendations based on out-of-range values."""


IMAGE_TYPE_PROMPT = """Look at this image. Reply with exactly one word:
FOOD — if it shows food or a meal
SUPPLEMENT — if it shows a supplement bottle, pill, or vitamin label
BLOODTEST — if it shows a blood test result, lab report, or medical test
OTHER — anything else"""


async def _detect_image_type(image_b64: str) -> str:
    msg = await client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=10,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}},
                {"type": "text", "text": IMAGE_TYPE_PROMPT}
            ]
        }]
    )
    return msg.content[0].text.strip().upper()


async def _analyze_image(image_b64: str) -> dict:
    msg = await client.messages.create(
        model="claude-opus-4-7",
        max_tokens=400,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}},
                {"type": "text", "text": FOOD_PROMPT}
            ]
        }]
    )
    text = msg.content[0].text.strip()

    if text == "NOT_FOOD":
        return {"valid": False}

    def extract(key):
        m = re.search(rf"^{key}:\s*(.+)$", text, re.MULTILINE)
        return m.group(1).strip() if m else "—"

    return {
        "valid": True,
        "item": extract("ITEM"),
        "portion": extract("PORTION"),
        "nutrients": extract("NUTRIENTS"),
        "hair_rating": extract("HAIR_RATING"),
        "tip": extract("TIP"),
    }


async def _analyze_blood_test(image_b64: str) -> str:
    msg = await client.messages.create(
        model="claude-opus-4-7",
        max_tokens=1000,
        messages=[{
            "role": "user",
            "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image_b64}},
                {"type": "text", "text": BLOOD_TEST_PROMPT}
            ]
        }]
    )
    return msg.content[0].text.strip()


async def bloodtest_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Called via /bloodtest command — next photo sent will be treated as a blood test."""
    context.user_data["mode"] = "bloodtest"
    await update.message.reply_text("🩸 Ready. Send the blood test photo now.")


async def photo_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("🔍 Detecting...")
    try:
        photo = update.message.photo[-1]
        file = await context.bot.get_file(photo.file_id)
        image_bytes = await file.download_as_bytearray()
        image_b64 = base64.standard_b64encode(bytes(image_bytes)).decode()

        image_type = await _detect_image_type(image_b64)
        await msg.edit_text(f"🔍 Analyzing as {image_type.lower()}...")

        if image_type == "BLOODTEST":
            await _handle_blood_test_photo(update, context, image_b64, msg)
        else:
            await _handle_food_photo(update, context, image_b64, msg)
    except Exception as e:
        await msg.edit_text(f"❌ Error: {e}")


async def _handle_blood_test_photo(update: Update, context: ContextTypes.DEFAULT_TYPE, image_b64: str, msg):
    try:
        result = await _analyze_blood_test(image_b64)
        vault.log_blood_test(result)
        if len(result) > 4000:
            await msg.edit_text(result[:4000])
            await update.message.reply_text(result[4000:] + "\n\n_Logged to LifeOS_")
        else:
            await msg.edit_text(result + "\n\n_Logged to LifeOS_")
    except Exception as e:
        await msg.edit_text(f"❌ Error: {e}")


async def _handle_food_photo(update: Update, context: ContextTypes.DEFAULT_TYPE, image_b64: str, msg):
    try:
        result = await _analyze_image(image_b64)

        if not result["valid"]:
            await msg.edit_text("❓ Couldn't identify food or supplement. Try a clearer photo.")
            return

        vault.log_food(result["item"], result["nutrients"], result["hair_rating"], result["tip"])

        reply = (
            f"**{result['item']}**\n"
            f"📏 Portion: {result['portion']}\n\n"
            f"💇 Hair nutrients:\n{result['nutrients']}\n\n"
            f"Hair health: {result['hair_rating']}\n\n"
            f"💡 {result['tip']}\n\n"
            f"_Logged to LifeOS_"
        )
        await msg.edit_text(reply, parse_mode="Markdown")
    except anthropic.BadRequestError as e:
        if "credit balance" in str(e):
            await msg.edit_text("❌ Anthropic API has no credits. Add credits at console.anthropic.com → Plans & Billing.")
        else:
            await msg.edit_text(f"❌ API error: {e}")
    except Exception as e:
        await msg.edit_text(f"❌ Error: {e}")


async def supplement_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args:
        await update.message.reply_text(
            "Usage: /supplement <name> <dose>\nExample: /supplement Biotin 5000mcg"
        )
        return

    name = args[0] if len(args) == 1 else " ".join(args[:-1])
    dose = args[-1] if len(args) > 1 else "unspecified"

    msg = await update.message.reply_text(f"💊 Checking {name}...")

    response = await client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=200,
        messages=[{"role": "user", "content": SUPPLEMENT_PROMPT.format(name=name, dose=dose)}]
    )
    notes = response.content[0].text.strip()

    vault.log_supplement(name, dose, notes)

    await msg.edit_text(
        f"💊 **{name}** — {dose}\n\n{notes}\n\n_Logged to LifeOS_",
        parse_mode="Markdown"
    )


async def workout_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    args = context.args
    if not args:
        await update.message.reply_text(
            "Usage: /workout <exercise> <details>\nExample: /workout Running 5km 30min"
        )
        return

    exercise = args[0]
    details = " ".join(args[1:]) if len(args) > 1 else ""

    vault.log_workout(exercise, details)
    await update.message.reply_text(f"🏋️ **{exercise}** logged!\n{details}\n\n_Saved to LifeOS_", parse_mode="Markdown")


async def goals_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    goals = vault.get_active_goals()
    await update.message.reply_text(f"🎯 **Active Goals**\n\n{goals}", parse_mode="Markdown")


async def review_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = await update.message.reply_text("📊 Generating weekly review...")

    overview = vault.get_health_overview()

    response = await client.messages.create(
        model="claude-haiku-4-5-20251001",
        max_tokens=400,
        messages=[{
            "role": "user",
            "content": f"Based on this health wiki overview, give a brief weekly health review with 3 bullets: what's good, what needs attention, one action for this week.\n\n{overview}"
        }]
    )

    review_text = response.content[0].text.strip()
    await msg.edit_text(f"📊 **Weekly Health Review**\n\n{review_text}", parse_mode="Markdown")


def build_protocol_message() -> str:
    from datetime import date
    today = date.today()
    day = today.weekday()  # 0=Mon, 6=Sun
    day_name = today.strftime("%A")

    ZINC_DAYS = {0, 2, 4, 6}
    STAMP_DAY = 2
    WASH_DAY = 5

    zinc = "✅ Zinc 50mg — with dinner" if day in ZINC_DAYS else "❌ No zinc today"
    stamp = "\n🪡 *DERMA STAMP night* — skip evening Minoxidil, resume tomorrow AM" if day == STAMP_DAY else ""
    wash = "\n🧴 *Wash day* — Mielle Shampoo before Minoxidil" if day == WASH_DAY else ""
    minox_eve = "❌ Skip Minoxidil — derma stamp day" if day == STAMP_DAY else "✅ Minoxidil (before bed, dry scalp)"

    return (
        f"💊 *Protocol — {day_name} {today.isoformat()}*{stamp}{wash}\n\n"
        f"*🌅 Morning*\n"
        f"• Finasteride 1mg\n"
        f"• D3 + K2 5000 IU — with breakfast\n"
        f"• Fish Oil 1000mg — with breakfast\n"
        f"• Collagen 3000mg — in coffee/water\n"
        f"• Minoxidil topical — dry scalp\n"
        f"• Mielle Oil — massage 5 min\n\n"
        f"*☀️ Lunch*\n"
        f"• Iron Bisglycinate — with food + vitamin C\n"
        f"• Vitamin B6 25mg\n"
        f"• Hair Skin & Nails (check for biotin)\n\n"
        f"*🌙 Evening*\n"
        f"• {zinc}\n"
        f"• Magnesium Citrate 250mg\n"
        f"• Pumpkin Seeds — handful\n"
        f"• {minox_eve}\n"
    )


async def protocol_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(build_protocol_message(), parse_mode="Markdown")


async def start_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    import datetime
    import pytz

    chat_id = update.effective_chat.id

    # Save chat ID for daily scheduler
    chat_id_file = os.path.join(os.path.dirname(__file__), "chat_id.txt")
    with open(chat_id_file, "w") as f:
        f.write(str(chat_id))

    # Schedule daily protocol at 8:30 AM if not already scheduled
    tz = pytz.timezone(os.getenv("TIMEZONE", "America/New_York"))
    send_time = datetime.time(hour=8, minute=30, tzinfo=tz)
    jobs = context.job_queue.get_jobs_by_name("daily_protocol")
    if not jobs:
        context.job_queue.run_daily(
            lambda ctx: ctx.bot.send_message(chat_id=chat_id, text=build_protocol_message(), parse_mode="Markdown"),
            time=send_time,
            name="daily_protocol",
            data=chat_id
        )
        schedule_note = "\n\n✅ *Daily protocol reminder set for 8:30 AM*"
    else:
        schedule_note = "\n\n✅ *Daily reminder already active at 8:30 AM*"

    await update.message.reply_text(
        "👋 *LifeOS Bot*\n\n"
        "📸 Send a photo → food or supplement recognition\n"
        "💊 /supplement Biotin 5000mcg → log supplement\n"
        "🏋️ /workout Running 5km → log exercise\n"
        "🎯 /goals → view active goals\n"
        "📊 /review → weekly health summary\n"
        "💊 /protocol → today's supplement schedule"
        + schedule_note,
        parse_mode="Markdown"
    )
