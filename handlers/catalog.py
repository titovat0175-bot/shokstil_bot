import db
from keyboards import categories_kb, product_kb, products_kb, variant_qty_kb
from services.preorder_notify import notify_admins_new_preorder
from utils.messaging import replace_with_text, show_product, show_variant
from utils.text import category_title, format_product_text, format_variant_text


def register(bot):
    @bot.callback_query_handler(func=lambda c: c.data == "catalog")
    def cb_catalog(call):
        uid = call.from_user.id
        replace_with_text(
            bot,
            call.message.chat.id,
            call.message.message_id,
            "Выберите категорию:",
            categories_kb(),
            user_id=uid,
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("cat:"))
    def cb_category(call):
        category = call.data.split(":", 1)[1]
        products = db.get_products_by_category(category)
        label = category_title(category)
        text = f"{label}\n\n" + ("Выберите товар:" if products else "Товары пока не добавлены.")
        replace_with_text(
            bot,
            call.message.chat.id,
            call.message.message_id,
            text,
            products_kb(products, category),
            user_id=call.from_user.id,
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("prod:"))
    def cb_product(call):
        product_id = int(call.data.split(":", 1)[1])
        product = db.get_product(product_id)
        if not product:
            bot.answer_callback_query(call.id, "Товар не найден.", show_alert=True)
            return
        variants = db.get_variants(product_id)
        show_product(
            bot,
            call.message.chat.id,
            call.message.message_id,
            product,
            format_product_text(product, variants),
            product_kb(product_id, variants, call.from_user.id),
            user_id=call.from_user.id,
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("back_cat:"))
    def cb_back_cat(call):
        product_id = int(call.data.split(":", 1)[1])
        product = db.get_product(product_id)
        if product:
            products = db.get_products_by_category(product["category"])
            label = category_title(product["category"])
            replace_with_text(
                bot,
                call.message.chat.id,
                call.message.message_id,
                f"{label}\n\nВыберите товар:",
                products_kb(products, product["category"]),
                user_id=call.from_user.id,
            )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("var:"))
    def cb_variant(call):
        variant_id = int(call.data.split(":", 1)[1])
        variant = db.get_variant(variant_id)
        if not variant or variant["quantity"] <= 0:
            bot.answer_callback_query(call.id, "Этот вариант недоступен.", show_alert=True)
            return
        product = db.get_product(variant["product_id"])
        show_variant(
            bot,
            call.message.chat.id,
            call.message.message_id,
            product,
            variant,
            format_variant_text(product, variant),
            variant_qty_kb(variant_id, variant["quantity"]),
            user_id=call.from_user.id,
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("preord:"))
    def cb_preorder(call):
        variant_id = int(call.data.split(":", 1)[1])
        variant = db.get_variant(variant_id)
        if not variant:
            bot.answer_callback_query(call.id, "Вариант не найден.", show_alert=True)
            return
        if variant["quantity"] > 0:
            product = db.get_product(variant["product_id"])
            show_variant(
                bot,
                call.message.chat.id,
                call.message.message_id,
                product,
                variant,
                format_variant_text(product, variant),
                variant_qty_kb(variant_id, variant["quantity"]),
                user_id=call.from_user.id,
            )
            bot.answer_callback_query(call.id, "Товар уже в наличии!")
            return
        if not variant["expected"]:
            bot.answer_callback_query(call.id, "Предзаказ для этой позиции недоступен.", show_alert=True)
            return
        user_id = call.from_user.id
        if db.has_preorder(user_id, variant_id):
            bot.answer_callback_query(call.id, "Вы уже подписаны на уведомление.", show_alert=True)
            return
        db.add_preorder(user_id, variant_id)
        product = db.get_product(variant["product_id"])
        notify_admins_new_preorder(bot, call.from_user, product, variant)
        bot.answer_callback_query(call.id, "Подписка оформлена!")
        replace_with_text(
            bot,
            call.message.chat.id,
            call.message.message_id,
            f"✅ <b>Предзаказ оформлен</b>\n\n"
            f"<b>{product['name']}</b>\n"
            f"{variant['size']} / {variant['color']}\n\n"
            f"Мы сообщим вам, когда товар поступит на склад.\n"
            f"Все подписки — в меню «⏳ Предзаказ».",
            product_kb(variant["product_id"], db.get_variants(variant["product_id"]), user_id),
            user_id=user_id,
        )
