import logging

import db
from config import ADMIN_IDS

logger = logging.getLogger(__name__)


def notify_admins_new_preorder(bot, user, product, variant) -> None:
    from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

    profile = db.get_user_profile(user.id)
    username = user.username or (profile["username"] if profile else None) or "—"
    name = user.first_name or ""
    if user.last_name:
        name = f"{name} {user.last_name}".strip()
    if profile and profile["customer_name"]:
        name = profile["customer_name"]
    phone = profile["phone"] if profile else None
    text = (
        f"⏳ <b>Новый предзаказ!</b>\n\n"
        f"<b>{product['name']}</b>\n"
        f"{variant['size']} / {variant['color']}\n"
        f"Цена: {product['price']:.0f} ₽\n\n"
        f"👤 {name or '—'}\n"
        f"📞 {phone or '—'}\n"
        f"Telegram: @{username} (id: {user.id})\n\n"
        f"Клиент ждёт поступления. Когда товар появится на складе — "
        f"ему придёт уведомление автоматически."
    )
    kb = InlineKeyboardMarkup()
    kb.row(
        InlineKeyboardButton(
            "📋 Подробности",
            callback_data=f"adm:preord:{user.id}:{variant['id']}",
        )
    )
    for admin_id in ADMIN_IDS:
        try:
            bot.send_message(admin_id, text, reply_markup=kb)
        except Exception as exc:
            logger.warning("Не удалось уведомить админа %s: %s", admin_id, exc)


def send_restock_notifications(bot, variant_id: int, user_ids: list[int]) -> None:
    if not user_ids:
        return
    variant = db.get_variant(variant_id)
    if not variant or variant["quantity"] <= 0:
        return
    product = db.get_product(variant["product_id"])
    text = (
        f"🔔 <b>Товар поступил!</b>\n\n"
        f"<b>{product['name']}</b>\n"
        f"Размер: {variant['size']}\n"
        f"Цвет: {variant['color']}\n"
        f"В наличии: {variant['quantity']} шт.\n"
        f"Цена: {product['price']:.0f} ₽\n\n"
        f"Откройте «📂 Каталог» и оформите заказ."
    )
    for user_id in user_ids:
        try:
            bot.send_message(user_id, text)
        except Exception as exc:
            logger.warning("Не удалось уведомить user %s: %s", user_id, exc)


def send_restock_notifications_batch(bot, restocks: list[tuple[int, list[int]]]) -> None:
    for variant_id, user_ids in restocks:
        send_restock_notifications(bot, variant_id, user_ids)
