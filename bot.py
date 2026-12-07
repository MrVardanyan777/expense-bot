from dotenv import load_dotenv
load_dotenv()

from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, filters, ContextTypes
from datetime import datetime
from google.oauth2.service_account import Credentials
from datetime import datetime, timedelta
import gspread
import os
import json
import hashlib
from telegram.ext import ApplicationBuilder, MessageHandler, CommandHandler, filters, ContextTypes
import pytz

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
    {"red": 1.0,  "green": 0.85, "blue": 0.4},    # amber
    {"red": 0.68, "green": 0.92, "blue": 0.68},   # green
    {"red": 0.68, "green": 0.85, "blue": 1.0},    # blue
    {"red": 1.0,  "green": 0.6,  "blue": 0.6},    # red
    {"red": 0.85, "green": 0.7,  "blue": 1.0},    # purple
    {"red": 1.0,  "green": 0.93, "blue": 0.68},   # yellow
    {"red": 1.0,  "green": 0.75, "blue": 0.6},    # orange
    {"red": 0.6,  "green": 0.9,  "blue": 0.9},    # teal
    {"red": 0.9,  "green": 0.75, "blue": 0.85},   # pink
    {"red": 0.75, "green": 0.85, "blue": 0.75},   # sage
    {"red": 0.7,  "green": 0.8,  "blue": 1.0},    # cornflower
    {"red": 1.0,  "green": 0.7,  "blue": 0.85},   # rose
    {"red": 0.8,  "green": 1.0,  "blue": 0.8},    # mint
    {"red": 1.0,  "green": 0.9,  "blue": 0.7},    # peach
    {"red": 0.75, "green": 0.75, "blue": 1.0},    # lavender
    {"red": 0.65, "green": 0.95, "blue": 0.85},   # aqua
    {"red": 1.0,  "green": 0.8,  "blue": 0.65},   # salmon
    {"red": 0.85, "green": 0.95, "blue": 0.65},   # lime
    {"red": 0.9,  "green": 0.85, "blue": 1.0},    # lilac
    {"red": 0.65, "green": 0.85, "blue": 0.95},   # sky
]

keyboard = ReplyKeyboardMarkup(
    [
        [KeyboardButton("📅 Today"), KeyboardButton("🧾 Last 5")],
        [KeyboardButton("📆 This Week"), KeyboardButton("🗓 This Month")],
        [KeyboardButton("📋 Categories"), KeyboardButton("🗑 Undo Last")]
    ],
    resize_keyboard=True,
    is_persistent=True
)


def get_category_color(category):
    hash_value = int(hashlib.md5(category.lower().encode()).hexdigest(), 16)
    index = hash_value % len(PALETTE)
    return PALETTE[index]

def update_category_validation(new_category):
    """Add new category to dropdown validation if not already present."""
    all_rows = sheet.get_all_values()
    existing_categories = sorted(set(
        row[2].strip() for row in all_rows[1:] if len(row) > 2 and row[2].strip()
    ))

    if new_category.lower() not in [c.lower() for c in existing_categories]:
        existing_categories.append(new_category)
        existing_categories = sorted(set(existing_categories))

    validation_values = [{"userEnteredValue": cat} for cat in existing_categories]

    spreadsheet.batch_update({
        "requests": [{
            "setDataValidation": {
                "range": {
                    "sheetId": sheet.id,
                    "startRowIndex": 1,
                    "endRowIndex": 1000,
                    "startColumnIndex": 2,
                    "endColumnIndex": 3
                },
                "rule": {
                    "condition": {
                        "type": "ONE_OF_LIST",
                        "values": validation_values
                    },
                    "showCustomUi": True,
                    "strict": False
                }
            }
        }]
    })

def update_monthly_summary():
    """Refresh the Monthly Summary tab with current month's data."""
    existing_sheets = [s.title for s in spreadsheet.worksheets()]
    if "Monthly Summary" not in existing_sheets:
        summary_sheet = spreadsheet.add_worksheet(title="Monthly Summary", rows=100, cols=5)
    else:
        summary_sheet = spreadsheet.worksheet("Monthly Summary")
        summary_sheet.clear()

    all_rows = sheet.get_all_values()
    data_rows = all_rows[1:]

    current_month = datetime.now().strftime("%Y-%m")
    month_rows = [row for row in data_rows if row[0].startswith(current_month)]

    totals = {}
    for row in month_rows:
        if len(row) < 4:
            continue
        category = row[2].strip().lower()
        try:
            amount = float(row[3])
        except ValueError:
            continue
        totals[category] = totals.get(category, 0) + amount

    sorted_totals = sorted(totals.items(), key=lambda x: x[1], reverse=True)
    grand_total = sum(totals.values())

    month_label = datetime.now().strftime("%B %Y")
    output = []
    output.append([f"Monthly Summary — {month_label}", "", "", "", ""])
    output.append([""])
    output.append(["Category", "Amount (AMD)", "% of Total", "", ""])

    for category, amount in sorted_totals:
        percentage = (amount / grand_total * 100) if grand_total > 0 else 0
        output.append([category, amount, f"{percentage:.1f}%", "", ""])

    output.append([""])
    output.append(["TOTAL", grand_total, "100%", "", ""])

    summary_sheet.update("A1", output)

    spreadsheet.batch_update({
        "requests": [
            {
                "repeatCell": {
                    "range": {
                        "sheetId": summary_sheet.id,
                        "startRowIndex": 0,
                        "endRowIndex": 1
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"bold": True},
                            "backgroundColor": {"red": 1.0, "green": 0.85, "blue": 0.4}
                        }
                    },
                    "fields": "userEnteredFormat.textFormat.bold,userEnteredFormat.backgroundColor"
                }
            },
            {
                "repeatCell": {
                    "range": {
                        "sheetId": summary_sheet.id,
                        "startRowIndex": 2,
                        "endRowIndex": 3
                    },
                    "cell": {
                        "userEnteredFormat": {
                            "textFormat": {"bold": True}
                        }
                    },
                    "fields": "userEnteredFormat.textFormat.bold"
                }
            }
        ]
    })

def update_daily_total_column():
    """Write today's total only on the last transaction row of today."""
    all_rows = sheet.get_all_values()
    data_rows = all_rows[1:]

    today = datetime.now().strftime("%Y-%m-%d")
    running_total = 0
    last_row_number = None
    prev_last_row_number = None

    for i, row in enumerate(data_rows):
        if len(row) < 4 or row[0].strip() != today:
            continue
        try:
            amount = float(row[3])
        except ValueError:
            amount = 0.0

        running_total += amount
        prev_last_row_number = last_row_number
        last_row_number = i + 2  # 1-based + skip header

    if last_row_number is None:
        return

    updates = []

    # Clear previous last row's total if it moved
    if prev_last_row_number and prev_last_row_number != last_row_number:
        updates.append({
            "range": f"F{prev_last_row_number}",
            "values": [[""]]
        })

    # Write total on current last row
    updates.append({
        "range": f"F{last_row_number}",
        "values": [[running_total]]
    })

    sheet.spreadsheet.values_batch_update({
        "valueInputOption": "RAW",
        "data": updates
    })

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

    # Update dropdown validation with new category if needed
    update_category_validation(expense["category"])
    # Refresh monthly summary tab
    update_monthly_summary()
    # Update running daily total column
    update_daily_total_column()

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

async def week_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/week — show total spent this week (Monday to today)."""
    try:
        today = datetime.now()
        # Get Monday of current week
        monday = today - timedelta(days=today.weekday())
        monday_str = monday.strftime("%Y-%m-%d")
        today_str = today.strftime("%Y-%m-%d")

        all_rows = sheet.get_all_values()
        data_rows = all_rows[1:]

        # Filter rows from Monday to today
        week_rows = [
            row for row in data_rows
            if len(row) >= 4 and monday_str <= row[0].strip() <= today_str
        ]

        if not week_rows:
            await update.message.reply_text("No transactions this week.", reply_markup=keyboard)
            return

        # Aggregate by category
        totals = {}
        for row in week_rows:
            category = row[2].strip().lower()
            try:
                amount = float(row[3])
            except ValueError:
                continue
            totals[category] = totals.get(category, 0) + amount

        sorted_totals = sorted(totals.items(), key=lambda x: x[1], reverse=True)
        grand_total = sum(totals.values())

        lines = [f"📅 Week of {monday.strftime('%d %b')} — {today.strftime('%d %b')}\n"]
        for category, amount in sorted_totals:
            lines.append(f"• {category}: {amount:,.0f} AMD")
        lines.append(f"\n💰 Total: {grand_total:,.0f} AMD")

        await update.message.reply_text("\n".join(lines), reply_markup=keyboard)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}", reply_markup=keyboard)

async def month_summary(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/month — show total spent this month broken down by category."""
    try:
        current_month = datetime.now().strftime("%Y-%m")
        month_label = datetime.now().strftime("%B %Y")

        all_rows = sheet.get_all_values()
        data_rows = all_rows[1:]

        month_rows = [
            row for row in data_rows
            if len(row) >= 4 and row[0].strip().startswith(current_month)
        ]

        if not month_rows:
            await update.message.reply_text("No transactions this month.", reply_markup=keyboard)
            return

        # Aggregate by category
        totals = {}
        for row in month_rows:
            category = row[2].strip().lower()
            try:
                amount = float(row[3])
            except ValueError:
                continue
            totals[category] = totals.get(category, 0) + amount

        sorted_totals = sorted(totals.items(), key=lambda x: x[1], reverse=True)
        grand_total = sum(totals.values())

        lines = [f"🗓 {month_label}\n"]
        for category, amount in sorted_totals:
            percentage = (amount / grand_total * 100) if grand_total > 0 else 0
            lines.append(f"• {category}: {amount:,.0f} AMD ({percentage:.1f}%)")
        lines.append(f"\n💰 Total: {grand_total:,.0f} AMD")

        await update.message.reply_text("\n".join(lines), reply_markup=keyboard)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}", reply_markup=keyboard)

async def categories(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/categories — show most used categories."""
    try:
        all_rows = sheet.get_all_values()
        data_rows = all_rows[1:]

        # Count usage per category
        usage = {}
        for row in data_rows:
            if len(row) < 3 or not row[2].strip():
                continue
            category = row[2].strip().lower()
            usage[category] = usage.get(category, 0) + 1

        if not usage:
            await update.message.reply_text("No categories found.", reply_markup=keyboard)
            return

        # Sort by usage count descending
        sorted_usage = sorted(usage.items(), key=lambda x: x[1], reverse=True)

        lines = ["📋 Your categories (by usage):\n"]
        for category, count in sorted_usage:
            lines.append(f"• {category} ({count}x)")

        await update.message.reply_text("\n".join(lines), reply_markup=keyboard)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}", reply_markup=keyboard)

async def undo_last(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """/undo — show last entry and ask for confirmation."""
    try:
        all_rows = sheet.get_all_values()
        data_rows = all_rows[1:]

        if not data_rows:
            await update.message.reply_text("No entries to delete.", reply_markup=keyboard)
            return

        last_row = data_rows[-1]
        date, time, category, amount = last_row[0], last_row[1], last_row[2], last_row[3]
        note = last_row[4] if len(last_row) > 4 else ""
        note_part = f" — {note}" if note else ""

        # Store the row number to delete in context
        context.user_data["pending_delete_row"] = len(all_rows)

        confirm_keyboard = ReplyKeyboardMarkup(
            [
                [KeyboardButton("✅ Yes, delete it"), KeyboardButton("❌ Cancel")]
            ],
            resize_keyboard=True,
            is_persistent=True
        )

        await update.message.reply_text(
            f"🗑 Delete this entry?\n\n"
            f"📅 {date} {time}\n"
            f"📂 {category} — {float(amount):,.0f} AMD{note_part}",
            reply_markup=confirm_keyboard
        )
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {str(e)}", reply_markup=keyboard)

async def confirm_delete(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Handle confirmation or cancellation of delete."""
    text = update.message.text

    if text == "✅ Yes, delete it":
        row_to_delete = context.user_data.get("pending_delete_row")
        if not row_to_delete:
            await update.message.reply_text("Nothing to delete.", reply_markup=keyboard)
            return
        try:
            sheet.delete_rows(row_to_delete)
            context.user_data.pop("pending_delete_row", None)

            # Refresh daily total column and monthly summary
            update_daily_total_column()
            update_monthly_summary()

            await update.message.reply_text("✅ Last entry deleted.", reply_markup=keyboard)
        except Exception as e:
            await update.message.reply_text(f"❌ Failed to delete: {str(e)}", reply_markup=keyboard)

    elif text == "❌ Cancel":
        context.user_data.pop("pending_delete_row", None)
        await update.message.reply_text("Cancelled. Nothing was deleted.", reply_markup=keyboard)

async def send_daily_summary(context: ContextTypes.DEFAULT_TYPE):
    """Scheduled job — sends daily summary at 23:00 Yerevan time."""
    try:
        chat_id = os.getenv("CHAT_ID")
        current_month = datetime.now().strftime("%Y-%m")
        today = datetime.now().strftime("%Y-%m-%d")

        all_rows = sheet.get_all_values()
        data_rows = all_rows[1:]

        today_rows = [row for row in data_rows if len(row) >= 4 and row[0].strip() == today]

        if not today_rows:
            await context.bot.send_message(
                chat_id=chat_id,
                text="🌙 No expenses logged today."
            )
            return

        totals = {}
        for row in today_rows:
            category = row[2].strip().lower()
            try:
                amount = float(row[3])
            except ValueError:
                continue
            totals[category] = totals.get(category, 0) + amount

        sorted_totals = sorted(totals.items(), key=lambda x: x[1], reverse=True)
        grand_total = sum(totals.values())

        lines = [f"🌙 Daily Summary — {datetime.now().strftime('%d %b %Y')}\n"]
        for category, amount in sorted_totals:
            percentage = (amount / grand_total * 100) if grand_total > 0 else 0
            lines.append(f"• {category}: {amount:,.0f} AMD ({percentage:.1f}%)")
        lines.append(f"\n💰 Total spent today: {grand_total:,.0f} AMD")

        await context.bot.send_message(chat_id=chat_id, text="\n".join(lines))
    except Exception as e:
        print(f"Daily summary error: {str(e)}")

async def get_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Your chat ID: `{update.effective_chat.id}`")

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text

    if text == "📅 Today":
        await today_summary(update, context)
        return
    if text == "🧾 Last 5":
        await last5(update, context)
        return
    if text == "📆 This Week":
        await week_summary(update, context)
        return
    if text == "🗓 This Month":
        await month_summary(update, context)
        return
    if text == "📋 Categories":
        await categories(update, context)
        return
    if text == "🗑 Undo Last":
        await undo_last(update, context)
        return
    if text == "✅ Yes, delete it" or text == "❌ Cancel":
        await confirm_delete(update, context)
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

# Schedule daily summary at 23:00 Yerevan time
yerevan_tz = pytz.timezone("Asia/Yerevan")
app.job_queue.run_daily(
    send_daily_summary,
    time=datetime.strptime("23:00", "%H:%M").replace(tzinfo=yerevan_tz).timetz()
)

app.add_handler(CommandHandler("start", start))
app.add_handler(CommandHandler("today", today_summary))
app.add_handler(CommandHandler("last5", last5))
app.add_handler(CommandHandler("week", week_summary))
app.add_handler(CommandHandler("month", month_summary))
app.add_handler(CommandHandler("categories", categories))
app.add_handler(CommandHandler("undo", undo_last))
app.add_handler(CommandHandler("myid", get_id))
app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))

print("Bot is running...")
app.run_polling()