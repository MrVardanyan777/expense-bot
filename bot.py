# pyrefly: ignore[missing-import]
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, MessageHandler, filters, ContextTypes
from datetime import datetime
import gspread
from google.oauth2.service_account import Credentials
import os
import json

# Google Sheets setup
creds_json = os.getenv("GOOGLE_CREDENTIALS")
creds_dict = json.loads(creds_json)
creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
client = gspread.authorize(creds)
sheet = client.open_by_key(SPREADSHEET_ID).sheet1

load_dotenv()

TOKEN = os.getenv("TOKEN")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")

# Google Sheets setup
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
creds = Credentials.from_service_account_file("credentials.json", scopes=SCOPES)
client = gspread.authorize(creds)
sheet = client.open_by_key(SPREADSHEET_ID).sheet1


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
        note_part = f" — {expense['note']}" if expense['note'] else ""
        reply = f"✅ Logged: {expense['category']} — {expense['amount']:,.0f} AMD{note_part}"
    except Exception as e:
        reply = f"❌ Parsed but failed to save: {str(e)}"

    await update.message.reply_text(reply)


app = ApplicationBuilder().token(TOKEN).build()
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

print("Bot is running...")
app.run_polling()