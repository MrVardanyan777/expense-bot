from dotenv import load_dotenv
load_dotenv()

from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, filters, ContextTypes
from datetime import datetime
from google.oauth2.service_account import Credentials
import gspread
import os
import json
import hashlib

TOKEN = os.getenv("TOKEN")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
creds_json = os.getenv("GOOGLE_CREDENTIALS")
creds_dict = json.loads(creds_json)
creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
client = gspread.authorize(creds)
spreadsheet = client.open_by_key(SPREADSHEET_ID)
sheet = spreadsheet.sheet1

# Color palette for auto-coloring rows by category
PALETTE = [
    {"red": 1.0,  "green": 0.85, "blue": 0.4},
    {"red": 0.68, "green": 0.92, "blue": 0.68},
    {"red": 0.68, "green": 0.85, "blue": 1.0},
    {"red": 1.0,  "green": 0.6,  "blue": 0.6},
    {"red": 0.85, "green": 0.7,  "blue": 1.0},
    {"red": 1.0,  "green": 0.93, "blue": 0.68},
    {"red": 1.0,  "green": 0.75, "blue": 0.6},
    {"red": 0.6,  "green": 0.9,  "blue": 0.9},
    {"red": 0.9,  "green": 0.75, "blue": 0.85},
    {"red": 0.75, "green": 0.85, "blue": 0.75},
]

keyboard = ReplyKeyboardMarkup(
    [[KeyboardButton("📅 Today"), KeyboardButton("🧾 Last 5")]],
    resize_keyboard=True,
    is_persistent=True
)


def get_category_color(category):
    hash_value = int(hashlib.md5(category.lower().encode()).hexdigest(), 16)
    index = hash_value % len(PALETTE)
    return PALETTE[index]


def get_today_rows():
    today = datetime.now().strftime("%Y-%m-%d")
    all_rows = sheet.get_all_values()
    return [row for row in all_rows[1:] if row[0] == today]


def get_daily_total():
    rows = get_today_rows()
    total = sum(float(row[3]) for row in rows if row[3])
    return total


def parse_expense(text):
    parts = text.strip().split()

    if len(parts) < 2:
        return None, "Send your expense like this: `lunch 1500` or `transport 800 taxi`"

    category = parts[0].lower()

    try:
        amount = float(parts[1])
    except ValueError:
        return None, f"'{parts[1]}' is not a valid amount. Example: `lunch 1500`"

    note = " ".join(parts[2:]) if len(parts) > 2 else ""

    expense = {
        "category": category,
        "amount": amount,
        "note": note
    }

    return expense, None


def log_to_sheet(expense):
    now = datetime.now()
    date = now.strftime("%Y-%m-%d")
    time = now.strftime("%H:%M")

    row = [date, time, expense["category"], expense["amount"], expense["note"]]
    sheet.append_row(row)

    # Apply color to the new row
    row_index = len(sheet.get_all_values()) - 1
    color = get_category_color(expense["category"])

    spreadsheet.batch_update({
        "requests": [{
            "repeatCell": {
                "range": {
                    "sheetId": sheet.id,
                    "startRowIndex": row_index,
                    "endRowIndex": row_index + 1
                },
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": color
                    }
                },
                "fields": "userEnteredFormat.backgroundColor"
            }
        }]
    })


async def today_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        total = get_daily_total()
        rows = get_today_rows()
        await update.message.reply_text(
            f"📅 Today's spending summary\n"
            f"Transactions: {len(rows)}\n"
            f"Total: {total:,.0f} AMD",
            reply_markup=keyboard
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}", reply_markup=keyboard)


async def last5(update: Update, context: ContextTypes.DEFAULT_TYPE):
    try:
        rows = get_today_rows()
        if not rows:
            await update.message.reply_text("No transactions logged today.", reply_markup=keyboard)
            return

        recent = rows[-5:]
        lines = []
        for row in reversed(recent):
            time, category, amount, note = row[1], row[2], row[3], row[4]
            note_part = f" — {note}" if note else ""
            lines.append(f"🕐 {time} | {category} | {float(amount):,.0f} AMD{note_part}")

        reply = "🧾 Last 5 transactions today:\n\n" + "\n".join(lines)
        await update.message.reply_text(reply, reply_markup=keyboard)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}", reply_markup=keyboard)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text

    if text == "📅 Today":
        await today_summary(update, context)
        return
    if text == "🧾 Last 5":
        await last5(update, context)
        return

    expense, error = parse_expense(text)

    if error:
        await update.message.reply_text(f"⚠️ {error}", reply_markup=keyboard)
        return

    try:
        log_to_sheet(expense)
        daily_total = get_daily_total()
        note_part = f" — {expense['note']}" if expense['note'] else ""
        reply = (
            f"✅ Logged: {expense['category']} — {expense['amount']:,.0f} AMD{note_part}\n"
            f"📊 Today's total: {daily_total:,.0f} AMD"
        )
    except Exception as e:
        reply = f"❌ Parsed but failed to save: {str(e)}"

    await update.message.reply_text(reply, reply_markup=keyboard)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "👋 Expense bot is ready.\nSend: `category amount note`\nExample: `lunch 1500`",
        reply_markup=keyboard
    )


app = ApplicationBuilder().token(TOKEN).build()
app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("today", today_summary))
app.add_handler(CommandHandler("last5", last5))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

print("Bot is running...")
app.run_polling()