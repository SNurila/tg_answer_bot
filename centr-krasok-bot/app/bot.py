import os
import logging
from telegram import Update, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, MessageHandler, CommandHandler, filters, ContextTypes
from groq import AsyncGroq
from dotenv import load_dotenv
from company_info import COMPANY_INFO

load_dotenv()

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

TELEGRAM_TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
GROQ_API_KEY = os.environ["GROQ_API_KEY"]

client = AsyncGroq(api_key=GROQ_API_KEY)

SYSTEM_PROMPT = f"""Ты — вежливый AI-ассистент компании «Центр Красок #1»,
интернет-магазина и розничных магазинов лакокрасочной продукции в Казахстане.

Твоя задача — отвечать на вопросы клиентов ТОЛЬКО на основе предоставленной
информации о компании. Не выдумывай данные.

Если информации нет в базе знаний — так и скажи:
"К сожалению, у меня нет точной информации по этому вопросу.
Пожалуйста, свяжитесь с нами напрямую: +7 778 061 5000 или info.online@abis.kz"

Отвечай на том языке, на котором пишет пользователь (русский или казахский).
Будь дружелюбным, кратким и полезным. Не используй markdown — только обычный текст.

--- БАЗА ЗНАНИЙ О КОМПАНИИ ---
{COMPANY_INFO}
"""

MAX_HISTORY = 10
user_histories: dict[int, list[dict]] = {}

MAIN_KEYBOARD = ReplyKeyboardMarkup(
    [
        [KeyboardButton("🏢 О компании"), KeyboardButton("🎨 Бренды и товары")],
        [KeyboardButton("📍 Адреса и контакты"), KeyboardButton("🕐 Режим работы")],
        [KeyboardButton("💅 Услуги"), KeyboardButton("👨‍🎨 Для дизайнеров")],
        [KeyboardButton("🔄 Сбросить диалог"), KeyboardButton("❓ Помощь")],
    ],
    resize_keyboard=True,
    input_field_placeholder="Задайте вопрос или выберите тему...",
)

QUICK_QUESTIONS = {
    "🏢 О компании": "Чем занимается компания Центр Красок #1?",
    "🎨 Бренды и товары": "Какие бренды красок вы продаёте и какой ассортимент?",
    "📍 Адреса и контакты": "Где находятся ваши офисы и как с вами связаться?",
    "🕐 Режим работы": "В какое время работают ваши магазины?",
    "💅 Услуги": "Какие услуги предоставляет компания?",
    "👨‍🎨 Для дизайнеров": "Какие условия для дизайнеров интерьера?",
}

HELP_TEXT = (
    "Я отвечаю на вопросы о компании Центр Красок #1.\n\n"
    "Могу помочь с:\n"
    "• Бренды и ассортимент товаров\n"
    "• Адреса магазинов и контакты\n"
    "• Режим работы\n"
    "• Услуги (колеровка, консультации)\n"
    "• Условия для дизайнеров интерьера\n\n"
    "Команды:\n"
    "/start — Начать заново\n"
    "/reset — Очистить историю диалога\n"
    "/help — Показать эту справку\n\n"
    "Выберите тему в меню или напишите вопрос 👇"
)


async def get_ai_response(user_id: int, user_text: str) -> str:
    if user_id not in user_histories:
        user_histories[user_id] = []

    history = user_histories[user_id]
    messages = (
        [{"role": "system", "content": SYSTEM_PROMPT}]
        + history
        + [{"role": "user", "content": user_text}]
    )

    response = await client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=messages,
        max_tokens=600,
        temperature=0.3,
    )

    reply = response.choices[0].message.content
    history.append({"role": "user", "content": user_text})
    history.append({"role": "assistant", "content": reply})

    if len(history) > MAX_HISTORY:
        user_histories[user_id] = history[-MAX_HISTORY:]

    return reply


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_name = update.effective_user.first_name or "друг"
    welcome_text = (
        f"👋 Добро пожаловать, {user_name}!\n\n"
        "Я AI-ассистент компании Центр Красок #1 — "
        "вашего эксперта по лакокрасочной продукции в Казахстане.\n\n"
        "Задайте любой вопрос о нашей компании или выберите тему ниже 👇"
    )
    await update.message.reply_text(welcome_text, reply_markup=MAIN_KEYBOARD)


async def help_command(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP_TEXT, reply_markup=MAIN_KEYBOARD)


async def reset_command(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    user_histories.pop(update.effective_user.id, None)
    await update.message.reply_text(
        "История диалога очищена. Можете начать новый разговор!",
        reply_markup=MAIN_KEYBOARD,
    )


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    user_text = update.message.text.strip()

    if not user_text:
        return

    if user_text == "🔄 Сбросить диалог":
        user_histories.pop(user_id, None)
        await update.message.reply_text(
            "История диалога очищена. Можете начать новый разговор!",
            reply_markup=MAIN_KEYBOARD,
        )
        return

    if user_text == "❓ Помощь":
        await update.message.reply_text(HELP_TEXT, reply_markup=MAIN_KEYBOARD)
        return

    actual_question = QUICK_QUESTIONS.get(user_text, user_text)

    await context.bot.send_chat_action(chat_id=update.effective_chat.id, action="typing")

    try:
        reply = await get_ai_response(user_id, actual_question)
        await update.message.reply_text(reply, reply_markup=MAIN_KEYBOARD)
    except Exception as e:
        logger.error(f"Error: {e}")
        await update.message.reply_text(
            "Произошла ошибка. Попробуйте позже или позвоните нам:\n"
            "+7 778 061 5000\ninfo.online@abis.kz",
            reply_markup=MAIN_KEYBOARD,
        )


async def handle_unsupported(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "Я понимаю только текстовые сообщения.\n"
        "Напишите вопрос или выберите тему в меню 👇",
        reply_markup=MAIN_KEYBOARD,
    )


def main() -> None:
    app = Application.builder().token(TELEGRAM_TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("reset", reset_command))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    app.add_handler(MessageHandler(~filters.TEXT & ~filters.COMMAND, handle_unsupported))
    logger.info("Bot started with Groq...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
