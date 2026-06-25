import logging

import db
from keyboards import checkout_saved_kb, contact_phone_kb, main_menu
from services import cart, state
from telebot.types import ReplyKeyboardRemove
from utils.messaging import finish_step, send_step

logger = logging.getLogger(__name__)


def format_saved_profile(profile) -> str:
    return (
        "📋 <b>Ваши сохранённые данные</b>\n\n"
        f"👤 {profile['customer_name']}\n"
        f"📞 {profile['phone']}\n"
        f"📍 {profile['address']}\n\n"
        "Подтвердите заказ или измените данные:"
    )


def start_checkout(bot, chat_id: int, user_id: int):
    items = cart.get_items(user_id)
    if not items:
        bot.send_message(chat_id, "Корзина пуста.")
        return

    profile = db.get_user_profile(user_id)
    if db.profile_is_complete(profile):
        send_step(
            bot,
            chat_id,
            user_id,
            format_saved_profile(profile),
            reply_markup=checkout_saved_kb(),
        )
        return

    state.set_state(user_id, "checkout_name")
    send_step(bot, chat_id, user_id, "Введите ваше имя для доставки:")


def complete_order(bot, chat_id: int, user_id: int, username, name: str, phone: str, address: str, user_message_id=None):
    items = cart.get_items(user_id)
    if not items:
        finish_step(bot, chat_id, user_id, "Корзина пуста. Заказ не оформлен.", user_message_id=user_message_id)
        return False

    for item in items:
        variant = db.get_variant(item["variant_id"])
        if not variant or variant["quantity"] < item["quantity"]:
            finish_step(
                bot,
                chat_id,
                user_id,
                f"❌ Недостаточно товара «{item['product_name']}» "
                f"({item['size']} / {item['color']}). Проверьте корзину.",
                user_message_id=user_message_id,
            )
            return False

    total = cart.total_price(items)
    order_id = db.create_order(
        user_id=user_id,
        username=username,
        name=name,
        phone=phone,
        address=address,
        items=items,
        total=total,
    )

    for item in items:
        db.decrease_stock(item["variant_id"], item["quantity"], order_id=order_id)

    db.save_user_profile(user_id, username, name, phone, address)
    cart.clear(user_id)

    items_text = "\n".join(
        f"• {i['product_name']} — {i['size']} / {i['color']} × {i['quantity']} = "
        f"{i['price'] * i['quantity']:.0f} ₽"
        for i in items
    )
    pre_count = db.count_user_preorders(user_id)
    finish_step(
        bot,
        chat_id,
        user_id,
        f"✅ <b>Заказ №{order_id} оформлен!</b>\n\n"
        f"{items_text}\n\n"
        f"<b>Итого: {total:.0f} ₽</b>\n\n"
        f"👤 {name}\n📞 {phone}\n📍 {address}\n\n"
        f"Менеджер свяжется с вами для подтверждения.",
        reply_markup=main_menu(cart.is_admin(user_id), 0, pre_count),
        user_message_id=user_message_id,
    )

    admin_text = (
        f"🆕 <b>Новый заказ №{order_id}</b>\n\n"
        f"Клиент: {name}\n"
        f"Телефон: {phone}\n"
        f"Адрес: {address}\n"
        f"Telegram: @{username or '—'} (id: {user_id})\n\n"
        f"{items_text}\n\n"
        f"<b>Итого: {total:.0f} ₽</b>"
    )
    from config import ADMIN_IDS

    for admin_id in ADMIN_IDS:
        try:
            bot.send_message(admin_id, admin_text)
        except Exception as exc:
            logger.warning("Не удалось отправить заказ админу %s: %s", admin_id, exc)
    return True


def register(bot):
    @bot.callback_query_handler(func=lambda c: c.data == "checkout:confirm")
    def cb_checkout_confirm(call):
        profile = db.get_user_profile(call.from_user.id)
        if not db.profile_is_complete(profile):
            bot.answer_callback_query(call.id, "Данные не найдены.", show_alert=True)
            start_checkout(bot, call.message.chat.id, call.from_user.id)
            return
        ok = complete_order(
            bot,
            call.message.chat.id,
            call.from_user.id,
            call.from_user.username,
            profile["customer_name"],
            profile["phone"],
            profile["address"],
        )
        if ok:
            from utils.messaging import safe_delete
            safe_delete(bot, call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data == "checkout:edit")
    def cb_checkout_edit(call):
        profile = db.get_user_profile(call.from_user.id)
        state.set_state(
            call.from_user.id,
            "checkout_name",
            preset_name=profile["customer_name"] if profile else "",
        )
        preset = f"\n\nТекущее: <b>{profile['customer_name']}</b>" if profile and profile["customer_name"] else ""
        send_step(
            bot,
            call.message.chat.id,
            call.from_user.id,
            f"Введите ваше имя для доставки:{preset}",
            reply_markup=ReplyKeyboardRemove(),
        )
        from utils.messaging import safe_delete
        safe_delete(bot, call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "checkout_name")
    def checkout_name(message):
        state.set_state(message.from_user.id, "checkout_phone", customer_name=message.text.strip())
        profile = db.get_user_profile(message.from_user.id)
        hint = f"\n\nТекущий: <b>{profile['phone']}</b>" if profile and profile["phone"] else ""
        send_step(
            bot,
            message.chat.id,
            message.from_user.id,
            f"Укажите номер телефона — нажмите кнопку ниже или введите вручную:{hint}",
            reply_markup=contact_phone_kb(),
            user_message_id=message.message_id,
        )

    @bot.message_handler(
        content_types=["text", "contact"],
        func=lambda m: state.get_step(m.from_user.id) == "checkout_phone",
    )
    def checkout_phone(message):
        prev = state.get_state(message.from_user.id)
        if message.content_type == "contact" and message.contact:
            phone = message.contact.phone_number
        else:
            phone = message.text.strip()
        state.set_state(
            message.from_user.id,
            "checkout_address",
            customer_name=prev["customer_name"],
            phone=phone,
        )
        profile = db.get_user_profile(message.from_user.id)
        hint = f"\n\nТекущий: <b>{profile['address']}</b>" if profile and profile["address"] else ""
        send_step(
            bot,
            message.chat.id,
            message.from_user.id,
            f"Введите адрес доставки (город, улица, дом):{hint}",
            reply_markup=ReplyKeyboardRemove(),
            user_message_id=message.message_id,
        )

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "checkout_address")
    def checkout_address(message):
        prev = state.get_state(message.from_user.id)
        complete_order(
            bot,
            message.chat.id,
            message.from_user.id,
            message.from_user.username,
            prev["customer_name"],
            prev["phone"],
            message.text.strip(),
            user_message_id=message.message_id,
        )
