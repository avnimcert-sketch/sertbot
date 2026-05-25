import logging
import json
import os
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters, ConversationHandler
)

TOKEN = os.getenv("TOKEN", "8925843891:AAE49PF26ZwAo26Ep2a81zb-R1yROYBQlpI")
ADMIN_ID = None  # заполнится при первом /setadmin

# Файлы хранения
DATA_FILE = "data.json"

# Промокоды партнёров
PROMOKODS = {
    "МПС": "Павел Литвак (МП Селлер)",
    "MPS": "Павел Литвак (МП Селлер)",
    "КОВПАК": "Акселератор Ковпака",
    "KOVPAK": "Акселератор Ковпака",
    "АУДИТ": "Мероприятие Ковпака 2-3 июня",
    "AUDIT": "Мероприятие Ковпака 2-3 июня",
}

# Состояния диалога
WAITING_PRODUCT = 1
WAITING_DOCS = 2

logging.basicConfig(level=logging.INFO)

def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"leads": [], "deals": [], "admin_id": None}

def save_data(data):
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def get_admin_id():
    data = load_data()
    return data.get("admin_id")

def save_admin_id(user_id):
    data = load_data()
    data["admin_id"] = user_id
    save_data(data)

# ===== КОМАНДЫ АДМИНИСТРАТОРА =====

async def set_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Установить себя как администратора: /setadmin"""
    save_admin_id(update.effective_user.id)
    await update.message.reply_text(
        f"✅ Вы установлены как администратор.\nВаш ID: {update.effective_user.id}"
    )

async def deal_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Закрыть сделку: /deal ПРОМОКОД СУММА ИМЯ"""
    admin_id = get_admin_id()
    if update.effective_user.id != admin_id:
        return

    args = context.args
    if len(args) < 3:
        await update.message.reply_text(
            "Формат: /deal ПРОМОКОД СУММА ИМЯ\n"
            "Пример: /deal МПС 15000 Иванов Иван"
        )
        return

    promokod = args[0].upper()
    try:
        amount = int(args[1])
    except ValueError:
        await update.message.reply_text("Сумма должна быть числом")
        return

    client_name = " ".join(args[2:])
    partner = PROMOKODS.get(promokod, promokod)
    reward = 1000

    data = load_data()
    deal = {
        "date": datetime.now().strftime("%d.%m.%Y"),
        "client": client_name,
        "promokod": promokod,
        "partner": partner,
        "amount": amount,
        "reward": reward,
        "paid": False,
        "month": datetime.now().strftime("%m.%Y")
    }
    data["deals"].append(deal)
    save_data(data)

    await update.message.reply_text(
        f"✅ Сделка зафиксирована\n\n"
        f"👤 Клиент: {client_name}\n"
        f"💰 Сумма: {amount:,} руб.\n"
        f"🏷 Промокод: {promokod} ({partner})\n"
        f"🎁 Вознаграждение: {reward:,} руб."
    )

async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отчёт за месяц: /report"""
    admin_id = get_admin_id()
    if update.effective_user.id != admin_id:
        return

    data = load_data()
    current_month = datetime.now().strftime("%m.%Y")

    month_deals = [d for d in data["deals"] if d.get("month") == current_month]

    if not month_deals:
        await update.message.reply_text(f"За {current_month} сделок нет.")
        return

    # Группируем по партнёрам
    partners = {}
    for deal in month_deals:
        p = deal["partner"]
        if p not in partners:
            partners[p] = {"count": 0, "reward": 0, "paid": 0}
        partners[p]["count"] += 1
        partners[p]["reward"] += deal["reward"]
        if deal["paid"]:
            partners[p]["paid"] += deal["reward"]

    text = f"📊 Отчёт за {current_month}\n"
    text += "─" * 30 + "\n"
    total_reward = 0
    for partner, info in partners.items():
        unpaid = info["reward"] - info["paid"]
        text += f"\n👤 {partner}\n"
        text += f"   Документов: {info['count']}\n"
        text += f"   К выплате: {unpaid:,} руб.\n"
        total_reward += unpaid

    text += "\n" + "─" * 30
    text += f"\n💰 Итого к выплате: {total_reward:,} руб."

    await update.message.reply_text(text)

async def leads_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Список заявок: /leads"""
    admin_id = get_admin_id()
    if update.effective_user.id != admin_id:
        return

    data = load_data()
    leads = data.get("leads", [])

    if not leads:
        await update.message.reply_text("Заявок пока нет.")
        return

    # Последние 10
    recent = leads[-10:]
    text = f"📋 Последние заявки ({len(leads)} всего)\n\n"
    for lead in reversed(recent):
        text += f"📅 {lead['date']}\n"
        text += f"👤 {lead.get('name', 'Не указано')} (@{lead.get('username', '—')})\n"
        if lead.get('promokod'):
            text += f"🏷 Промокод: {lead['promokod']}\n"
        text += f"📦 {lead.get('product', 'Не указано')}\n"
        text += "─" * 20 + "\n"

    await update.message.reply_text(text)

async def paid_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отметить выплату: /paid ПРОМОКОД"""
    admin_id = get_admin_id()
    if update.effective_user.id != admin_id:
        return

    args = context.args
    if not args:
        await update.message.reply_text("Формат: /paid ПРОМОКОД\nПример: /paid МПС")
        return

    promokod = args[0].upper()
    current_month = datetime.now().strftime("%m.%Y")
    data = load_data()

    count = 0
    for deal in data["deals"]:
        if deal.get("promokod") == promokod and deal.get("month") == current_month and not deal.get("paid"):
            deal["paid"] = True
            count += 1

    save_data(data)

    if count > 0:
        await update.message.reply_text(f"✅ Выплата по промокоду {promokod} за {current_month} отмечена ({count} сделок)")
    else:
        await update.message.reply_text(f"Невыплаченных сделок по {promokod} за {current_month} не найдено")

# ===== ДИАЛОГ С КЛИЕНТОМ =====

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Приветствие"""
    user = update.effective_user
    text = update.message.text if update.message else ""

    # Определяем промокод если есть в /start параметре
    promokod = None
    if context.args:
        code = context.args[0].upper()
        if code in PROMOKODS:
            promokod = code
            context.user_data["promokod"] = promokod

    if promokod == "АУДИТ" or promokod == "AUDIT":
        greeting = (
            f"Привет{', ' + user.first_name if user.first_name else ''}! 👋\n\n"
            f"Рад что зашли с мероприятия — расскажите какой у вас товар или дайте ссылку на магазин, "
            f"сделаю бесплатный аудит прямо сейчас. 📋\n\n"
            f"Ваша скидка 10% по промокоду АУДИТ уже учтена. 🎁"
        )
    elif promokod == "МПС" or promokod == "MPS":
        greeting = (
            f"Привет{', ' + user.first_name if user.first_name else ''}! 👋\n\n"
            f"Пришли от Павла — отлично, расскажите какой у вас товар или дайте ссылку на магазин, "
            f"сделаю бесплатный аудит. 📋\n\n"
            f"Ваша скидка 10% по промокоду МПС уже учтена. 🎁"
        )
    else:
        greeting = (
            f"Привет{', ' + user.first_name if user.first_name else ''}! 👋\n\n"
            f"Я помогаю продавцам на Wildberries и Ozon разобраться с сертификацией.\n\n"
            f"С 1 октября 2026 года маркетплейсы автоматически проверяют каждый сертификат. "
            f"Если документ недействителен — карточка слетает, Честный знак блокирует товар.\n\n"
            f"Расскажите какой у вас товар или дайте ссылку на ваш магазин — "
            f"сделаю бесплатный аудит и скажу что нужно оформить. 📋"
        )

    await update.message.reply_text(greeting)
    return WAITING_PRODUCT

async def receive_product(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получаем описание товара"""
    user = update.effective_user
    product_text = update.message.text

    # Проверяем промокод в тексте
    promokod = context.user_data.get("promokod")
    for code in PROMOKODS:
        if code in product_text.upper():
            promokod = code
            context.user_data["promokod"] = promokod
            break

    context.user_data["product"] = product_text

    # Сохраняем лид
    data = load_data()
    lead = {
        "date": datetime.now().strftime("%d.%m.%Y %H:%M"),
        "user_id": user.id,
        "name": user.full_name,
        "username": user.username or "",
        "product": product_text,
        "promokod": promokod or "",
        "partner": PROMOKODS.get(promokod, "") if promokod else ""
    }
    data["leads"].append(lead)
    save_data(data)

    # Уведомляем админа
    admin_id = get_admin_id()
    if admin_id:
        notif = (
            f"🔔 Новая заявка!\n\n"
            f"👤 {user.full_name} (@{user.username or '—'})\n"
            f"📦 {product_text}\n"
        )
        if promokod:
            notif += f"🏷 Промокод: {promokod} ({PROMOKODS.get(promokod, '')})\n"
        try:
            await context.bot.send_message(chat_id=admin_id, text=notif)
        except:
            pass

    await update.message.reply_text(
        f"Отлично, принял! 👍\n\n"
        f"Есть ли у вас уже действующие документы на этот товар? "
        f"Если да — пришлите номер сертификата или декларации, проверю в реестре.\n\n"
        f"Если документов нет — просто напишите «нет» и я посчитаю что нужно оформить."
    )
    return WAITING_DOCS

async def receive_docs(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получаем инфо о документах"""
    docs_text = update.message.text
    product = context.user_data.get("product", "")
    promokod = context.user_data.get("promokod", "")

    # Обновляем лид
    data = load_data()
    for lead in reversed(data["leads"]):
        if lead.get("product") == product:
            lead["docs"] = docs_text
            break
    save_data(data)

    # Уведомляем админа
    admin_id = get_admin_id()
    if admin_id:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=f"📄 Документы по заявке:\n{docs_text}"
            )
        except:
            pass

    reply = (
        f"Принял, спасибо! ✅\n\n"
        f"Андрей свяжется с вами в течение часа и даст подробную консультацию.\n\n"
    )
    if promokod and promokod in PROMOKODS:
        reply += f"🎁 Ваша скидка по промокоду {promokod} уже учтена.\n\n"

    reply += f"Если срочно — пишите напрямую: @andremsksert"

    await update.message.reply_text(reply)
    return ConversationHandler.END

async def catch_promokod(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Ловим промокод если написан отдельно"""
    text = update.message.text.upper().strip()
    for code in PROMOKODS:
        if code in text:
            context.user_data["promokod"] = code
            await update.message.reply_text(
                f"Промокод {code} принят! 🎁\n\n"
                f"Расскажите какой у вас товар — сделаю бесплатный аудит."
            )
            return WAITING_PRODUCT
    return None

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Окей, если понадоблюсь — пишите! @andremsksert")
    return ConversationHandler.END

def main():
    app = Application.builder().token(TOKEN).build()

    # Диалог с клиентом
    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", start),
            MessageHandler(filters.TEXT & ~filters.COMMAND, catch_promokod),
        ],
        states={
            WAITING_PRODUCT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_product)
            ],
            WAITING_DOCS: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_docs)
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True
    )

    app.add_handler(conv)

    # Команды администратора
    app.add_handler(CommandHandler("setadmin", set_admin))
    app.add_handler(CommandHandler("deal", deal_command))
    app.add_handler(CommandHandler("report", report_command))
    app.add_handler(CommandHandler("leads", leads_command))
    app.add_handler(CommandHandler("paid", paid_command))

    print("Бот запущен...")
    app.run_polling()

if __name__ == "__main__":
    main()
