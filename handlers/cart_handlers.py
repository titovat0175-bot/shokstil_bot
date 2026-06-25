from keyboards import after_add_cart_kb, cart_kb, main_menu
from services import cart
from utils.messaging import refresh_main_menu, replace_with_text, send_step


def register(bot):
    @bot.message_handler(func=lambda m: m.text and m.text.startswith("🧺 Корзина"))
    def show_cart(message):
        items = cart.get_items(message.from_user.id)
        send_step(
            bot,
            message.chat.id,
            message.from_user.id,
            cart.format_cart(items),
            reply_markup=cart_kb(bool(items)),
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("qty:"))
    def cb_add_to_cart(call):
        import db

        _, variant_id, qty = call.data.split(":")
        variant_id = int(variant_id)
        qty = int(qty)
        variant = db.get_variant(variant_id)
        if not variant or variant["quantity"] < qty:
            bot.answer_callback_query(call.id, "Недостаточно товара на складе.", show_alert=True)
            return
        product = db.get_product(variant["product_id"])
        user_id = call.from_user.id
        cart.add_item(
            user_id,
            {
                "variant_id": variant_id,
                "product_name": product["name"],
                "size": variant["size"],
                "color": variant["color"],
                "quantity": qty,
                "price": product["price"],
            },
        )
        count = cart.total_quantity(cart.get_items(user_id))
        replace_with_text(
            bot,
            call.message.chat.id,
            call.message.message_id,
            f"✅ Добавлено в корзину:\n<b>{product['name']}</b> — "
            f"{variant['size']} / {variant['color']} × {qty}\n\n"
            f"🧺 В корзине: <b>{count}</b> шт.",
            after_add_cart_kb(),
            user_id=user_id,
        )
        bot.answer_callback_query(call.id, f"В корзине: {count} шт.")
        refresh_main_menu(
            bot,
            call.message.chat.id,
            user_id,
            cart.is_admin(user_id),
            text=f"🧺 В корзине: <b>{count}</b> шт.",
        )

    @bot.callback_query_handler(func=lambda c: c.data == "open_cart")
    def cb_open_cart(call):
        items = cart.get_items(call.from_user.id)
        send_step(
            bot,
            call.message.chat.id,
            call.from_user.id,
            cart.format_cart(items),
            reply_markup=cart_kb(bool(items)),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data == "clear_cart")
    def cb_clear_cart(call):
        cart.clear(call.from_user.id)
        replace_with_text(
            bot,
            call.message.chat.id,
            call.message.message_id,
            "🧺 Корзина очищена.",
            user_id=call.from_user.id,
        )
        refresh_main_menu(bot, call.message.chat.id, call.from_user.id, cart.is_admin(call.from_user.id))
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data == "checkout")
    def cb_checkout(call):
        from handlers.checkout import start_checkout

        items = cart.get_items(call.from_user.id)
        if not items:
            bot.answer_callback_query(call.id, "Корзина пуста.", show_alert=True)
            return
        start_checkout(bot, call.message.chat.id, call.from_user.id)
        bot.answer_callback_query(call.id)
