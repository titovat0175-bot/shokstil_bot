import logging

import telebot

import db
from config import BOT_TOKEN
from handlers import register_all

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")
register_all(bot)


def main():
    if not BOT_TOKEN:
        raise RuntimeError("Укажите BOT_TOKEN в файле .env")
    db.init_db()
    logger.info("Бот ShokStil запущен")
    bot.infinity_polling()


if __name__ == "__main__":
    main()
