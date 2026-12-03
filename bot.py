from dotenv import load_dotenv
load_dotenv()  # Must be first — loads .env before anything reads from it

from telegram import Update, ReplyKeyboardMarkup
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, filters, ContextTypes
from datetime import datetime
from google.oauth2.service_account import Credentials
import gspread
import os
import json

TOKEN = os.getenv("TOKEN")
SPREADSHEET_ID = os.getenv("SPREADSHEET_ID")

# Google Sheets setup
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]
creds_json = os.getenv("GOOGLE_CREDENTIALS")
creds_dict = json.loads(creds_json)
creds = Credentials.from_service_account_info(creds_dict, scopes=SCOPES)
client = gspread.authorize(creds)
sheet = client.open_by_key(SPREADSHEET_ID).sheet1

# Define the persistent button
TODAY_BUTTON_TEXT = "📊 Today's Total"
MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [[TODAY_BUTTON_TEXT]],
    resize_keyboard=True
)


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

    return {
        "category": category,
        "amount": amount,
        "note": note
    }, None


def log_to_sheet(expense):
    now = datetime.now()
    date = now.strftime("%Y-%m-%d")
    time = now.strftime("%H:%M")

    row = [date, time, expense["category"], expense["amount"], expense["note"]]
    sheet.append_row(row)


def get_today_total():
    today_str = datetime.now().strftime("%Y-%m-%d")
    rows = sheet.get_all_values()

    total = 0.0
    count = 0

    for row in rows:
        # Ensure row has at least Date (index 0) and Amount (index 3)
        if len(row) >= 4 and row[0] == today_str:
            try:
                # Strip commas just in case Google Sheets formatted the number
                total += float(str(row[3]).replace(",", ""))
                count += 1
            except ValueError:
                continue  # Skips header row or malformed entries

    return total, count


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Expense tracker ready! Send an expense (e.g., `lunch 1500`) or tap the button below.",
        reply_markup=MAIN_KEYBOARD
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()

    # Check if the user tapped the "Today's Total" button
    if text == TODAY_BUTTON_TEXT:
        try:
            total, count = get_today_total()
            reply = f"📅 **Today's Total:** {total:,.0f} AMD ({count} items)"
        except Exception as e:
            reply = f"❌ Failed to fetch total: {str(e)}"

        await update.message.reply_text(reply, reply_markup=MAIN_KEYBOARD, parse_mode="Markdown")
        return

    # Otherwise, process as a normal expense entry
    expense, error = parse_expense(text)

    if error:
        await update.message.reply_text(f"⚠️ {error}", reply_markup=MAIN_KEYBOARD)
        return

    try:
        log_to_sheet(expense)
        note_part = f" — {expense['note']}" if expense['note'] else ""
        reply = f"✅ Logged: {expense['category']} — {expense['amount']:,.0f} AMD{note_part}"
    except Exception as e:
        reply = f"❌ Parsed but failed to save: {str(e)}"

    await update.message.reply_text(reply, reply_markup=MAIN_KEYBOARD)


app = ApplicationBuilder().token(TOKEN).build()

# Add /start handler and text message handler
app.add_handler(CommandHandler("start", start))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

print("Bot is running...")
app.run_polling()