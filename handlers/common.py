import db
from config import HOW_TO_ORDER, WELCOME_TEXT
from keyboards import admin_menu_kb, main_menu, preorders_kb
from services import cart, state
from utils.messaging import delete_flow_screen, refresh_main_menu, replace_with_text, safe_delete, send_step
from utils.text import format_preorders_text, admin_panel_text


def register(bot):
    @bot.message_handler(commands=["start"])
    def cmd_start(message):
        state.clear_state(message.from_user.id)
        cart.get_items(message.from_user.id)
        count = cart.total_quantity(cart.get_items(message.from_user.id))
        pre_count = db.count_user_preorders(message.from_user.id)
        bot.send_message(
            message.chat.id,
            WELCOME_TEXT,
            reply_markup=main_menu(cart.is_admin(message.from_user.id), count, pre_count),
        )

    @bot.message_handler(func=lambda m: m.text and m.text.startswith("⏳ Предзаказ"))
    def show_preorders(message):
        user_id = message.from_user.id
        preorders = db.get_user_preorders(user_id)
        send_step(
            bot,
            message.chat.id,
            user_id,
            format_preorders_text(preorders),
            reply_markup=preorders_kb(preorders),
        )

    @bot.message_handler(func=lambda m: m.text == "📂 Каталог")
    def show_catalog(message):
        from keyboards import categories_kb

        send_step(
            bot,
            message.chat.id,
            message.from_user.id,
            "Выберите категорию:",
            reply_markup=categories_kb(),
        )

    @bot.message_handler(func=lambda m: m.text == "🛒 Как сделать заказ")
    def how_to_order(message):
        send_step(bot, message.chat.id, message.from_user.id, HOW_TO_ORDER)

    @bot.message_handler(func=lambda m: m.text == "📞 Контакты")
    def contacts(message):
        send_step(
            bot,
            message.chat.id,
            message.from_user.id,
            "📞 <b>Контакты</b>\n\n"
            "По вопросам заказа и наличия пишите менеджеру в Telegram.\n"
            "Время работы: ежедневно с 10:00 до 20:00.",
        )

    @bot.message_handler(func=lambda m: m.text == "⚙️ Панель продавца")
    def admin_panel(message):
        if not cart.is_admin(message.from_user.id):
            bot.send_message(message.chat.id, "У вас нет доступа к панели продавца.")
            return
        send_step(
            bot,
            message.chat.id,
            message.from_user.id,
            admin_panel_text(),
            reply_markup=admin_menu_kb(db.count_all_preorders()),
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("preord_cancel:"))
    def cb_preorder_cancel(call):
        variant_id = int(call.data.split(":", 1)[1])
        user_id = call.from_user.id
        if not db.remove_preorder(user_id, variant_id):
            bot.answer_callback_query(call.id, "Подписка не найдена.", show_alert=True)
            return
        preorders = db.get_user_preorders(user_id)
        replace_with_text(
            bot,
            call.message.chat.id,
            call.message.message_id,
            format_preorders_text(preorders),
            preorders_kb(preorders),
            user_id=user_id,
        )
        bot.answer_callback_query(call.id, "Подписка отменена")

    @bot.callback_query_handler(func=lambda c: c.data == "back:main")
    def cb_back_main(call):
        uid = call.from_user.id
        delete_flow_screen(bot, call.message.chat.id, uid)
        safe_delete(bot, call.message.chat.id, call.message.message_id)
        bot.answer_callback_query(call.id)
        refresh_main_menu(bot, call.message.chat.id, uid, cart.is_admin(uid))
