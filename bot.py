from dotenv import load_dotenv
load_dotenv()

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, filters, ContextTypes
from datetime import datetime
from google.oauth2.service_account import Credentials
import gspread
import os
import json

TOKEN = os.getenv("TOKEN")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")

SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
creds_json = os.getenv("GOOGLE_CREDENTIALS")
creds_dict = json.loads(creds_json)
creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
client = gspread.authorize(creds)
sheet = client.open_by_key(SPREADSHEET_ID).sheet1


def get_today_rows():
    """Return all rows from the sheet that match today's date."""
    today = datetime.now().strftime("%Y-%m-%d")
    all_rows = sheet.get_all_values()
    # Skip header row, filter by date column (index 0)
    return [row for row in all_rows[1:] if row[0] == today]


def get_daily_total():
    """Sum the amount column for all of today's rows."""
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


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    expense, error = parse_expense(text)

    if error:
        await update.message.reply_text(f"⚠️ {error}")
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

    await update.message.reply_text(reply)


async def today_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/today — show total spent today."""
    try:
        total = get_daily_total()
        rows = get_today_rows()
        await update.message.reply_text(
            f"📅 Today's spending summary\n"
            f"Transactions: {len(rows)}\n"
            f"Total: {total:,.0f} AMD"
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}")


async def last5(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/last5 — show last 5 transactions today."""
    try:
        rows = get_today_rows()
        if not rows:
            await update.message.reply_text("No transactions logged today.")
            return

        recent = rows[-5:]  # Last 5 rows
        lines = []
        for row in reversed(recent):  # Most recent first
            time, category, amount, note = row[1], row[2], row[3], row[4]
            note_part = f" — {note}" if note else ""
            lines.append(f"🕐 {time} | {category} | {float(amount):,.0f} AMD{note_part}")

        reply = "🧾 Last 5 transactions today:\n\n" + "\n".join(lines)
        await update.message.reply_text(reply)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}")


# Persistent keyboard shown at the bottom of the chat
keyboard = ReplyKeyboardMarkup(
    [["Today", "Last 5 logs"]],
    resize_keyboard=True,
    is_persistent=True
)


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