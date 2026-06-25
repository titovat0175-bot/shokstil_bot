import db
from config import CATEGORIES
from keyboards import (
    ORDER_STATUS_LABELS,
    admin_categories_kb,
    admin_draft_back_kb,
    admin_draft_confirm_kb,
    admin_delete_confirm_kb,
    admin_menu_kb,
    admin_movements_menu_kb,
    admin_order_kb,
    admin_orders_kb,
    admin_photo_menu_kb,
    admin_preorder_detail_kb,
    admin_preorders_kb,
    admin_product_categories_kb,
    admin_product_kb,
    admin_products_kb,
    admin_stock_products_kb,
    admin_variant_kb,
    admin_variants_kb,
    main_menu,
)
from services.admin_draft import draft_summary, empty_draft, variants_preview
from utils.text import (
    admin_panel_text,
    category_title,
    format_admin_preorder_detail,
    format_admin_preorders_text,
    format_preorders_text,
)
from utils.variants_parse import parse_variant_lines
from services import cart, state
from services.preorder_notify import send_restock_notifications, send_restock_notifications_batch
from utils.messaging import finish_step, replace_with_text, safe_delete, send_step


def admin_edit_or_replace(bot, call, text: str, reply_markup=None) -> None:
    uid = call.from_user.id
    replace_with_text(
        bot,
        call.message.chat.id,
        call.message.message_id,
        text,
        reply_markup,
        user_id=uid,
    )


def _format_variant_admin_text(variant_id: int, variant, expected: bool) -> str:
    pre_count = db.count_preorders(variant_id)
    photo_line = "📷 Фото: ✅" if variant["photo_file_id"] else "📷 Фото: ❌"
    expect_line = "⏳ Ожидается поступление" if expected else "Обычный вариант (нет в наличии)"
    lines = [
        f"Вариант: {variant['size']} / {variant['color']}",
        f"Остаток: {variant['quantity']} шт.",
        photo_line,
        expect_line,
    ]
    if pre_count:
        lines.append(f"\n<b>Подписчиков: {pre_count}</b>")
        for sub in db.get_variant_preorders(variant_id):
            name = sub["customer_name"] or (f"@{sub['username']}" if sub["username"] else f"id {sub['user_id']}")
            phone = f", {sub['phone']}" if sub["phone"] else ""
            lines.append(f"• {name}{phone} — {sub['created_at']}")
    return "\n".join(lines)


def _admin_panel_text() -> str:
    return admin_panel_text()


def _format_order(order, items) -> str:
    status = ORDER_STATUS_LABELS.get(order["status"], order["status"])
    lines = [
        f"📋 <b>Заказ №{order['id']}</b> — {status}",
        f"📅 {order['created_at']}",
        "",
        f"👤 {order['customer_name']}",
        f"📞 {order['phone']}",
        f"📍 {order['address']}",
        f"Telegram: @{order['username'] or '—'}",
        "",
        "<b>Состав:</b>",
    ]
    for item in items:
        subtotal = item["price"] * item["quantity"]
        lines.append(
            f"• {item['product_name']} — {item['size']} / {item['color']} "
            f"× {item['quantity']} = {subtotal:.0f} ₽"
        )
    lines.append(f"\n<b>Итого: {order['total']:.0f} ₽</b>")
    return "\n".join(lines)


MOVEMENT_ICONS = {
    "Продажа": "📤",
    "Поступление": "📥",
    "Новая модель": "🆕",
    "Корректировка остатка": "✏️",
    "Удаление позиции": "🗑",
    "Удаление товара": "❌",
}

MOVEMENT_TITLES = {
    "all": "📋 Все операции",
    "in": "📥 Поступления",
    "sale": "📤 Продажи",
    "adj": "✏️ Корректировки",
}

VARIANTS_HELP = (
    "📐 <b>Размеры, цвета и остатки</b>\n\n"
    "Введите списком — <b>каждый вариант с новой строки</b>:\n"
    "<code>размер, цвет, количество</code>\n\n"
    "<b>Примеры:</b>\n"
    "<code>38, чёрный, 5</code>\n"
    "<code>39, чёрный, 3</code>\n"
    "<code>38-40, белый, 2</code> — диапазон размеров\n"
    "<code>One Size, бежевый, 10</code> — для сумок"
)


def _format_movements_summary() -> str:
    summary = db.get_stock_summary()
    lines = ["📈 <b>Движение товара</b>", "", "<b>Сводка по складу:</b>"]
    if not summary:
        lines.append("Пока нет операций.")
    else:
        for row in summary:
            icon = MOVEMENT_ICONS.get(row["reason"], "•")
            delta = row["total_delta"]
            sign = "+" if delta > 0 else ""
            lines.append(f"{icon} {row['reason']}: {row['cnt']} шт., {sign}{delta} ед.")
    lines.append("\nВыберите раздел для просмотра:")
    return "\n".join(lines)


def _format_movements(log_rows, filter_key: str = "all") -> str:
    title = MOVEMENT_TITLES.get(filter_key, "📈 Движение")
    if not log_rows:
        return f"{title}\n\nЗаписей пока нет."
    lines = [f"{title}\n"]
    current_date = None
    for row in log_rows:
        date_part = (row["created_at"] or "")[:10]
        if date_part != current_date:
            current_date = date_part
            lines.append(f"\n📅 <b>{date_part}</b>")
        icon = MOVEMENT_ICONS.get(row["reason"], "•")
        sign = "+" if row["delta"] > 0 else ""
        order_hint = f" → заказ №{row['order_id']}" if row["order_id"] else ""
        lines.append(
            f"{icon} <b>{row['product_name']}</b>\n"
            f"   {row['size']} / {row['color']} · {sign}{row['delta']} шт. · "
            f"{row['reason']}{order_hint}\n"
            f"   <i>{row['created_at']}</i>"
        )
    return "\n".join(lines)


def _category_counts() -> dict:
    counts = {key: 0 for key in CATEGORIES}
    for product in db.get_all_products():
        counts[product["category"]] = counts.get(product["category"], 0) + 1
    return counts


def _go_to_photo_step(bot, chat_id: int, user_id: int, product_id: int, product_name: str):
    variants = db.get_variants(product_id)
    if not variants:
        count = cart.total_quantity(cart.get_items(user_id))
        finish_step(
            bot,
            chat_id,
            user_id,
            f"✅ Товар «{product_name}» сохранён в базе.",
            reply_markup=main_menu(cart.is_admin(user_id), count),
        )
        return
    state.set_state(
        user_id,
        "adm_variant_photos",
        product_id=product_id,
        product_name=product_name,
        variant_ids=[v["id"] for v in variants],
        variant_index=0,
    )
    _prompt_variant_photo(bot, chat_id, user_id)


def _prompt_variant_photo(bot, chat_id: int, user_id: int, user_message_id: int | None = None) -> None:
    prev = state.get_state(user_id)
    variant_ids = prev.get("variant_ids", [])
    idx = prev.get("variant_index", 0)
    if idx >= len(variant_ids):
        count = cart.total_quantity(cart.get_items(user_id))
        finish_step(
            bot,
            chat_id,
            user_id,
            f"✅ Товар «{prev.get('product_name', '')}» сохранён.\n"
            f"Фото по вариантам обработаны. Можно добавить или изменить их в карточке товара.",
            reply_markup=main_menu(cart.is_admin(user_id), count),
            user_message_id=user_message_id,
        )
        return
    variant = db.get_variant(variant_ids[idx])
    count = cart.total_quantity(cart.get_items(user_id))
    send_step(
        bot,
        chat_id,
        user_id,
        f"📷 <b>Фото: {variant['size']} / {variant['color']}</b> ({idx + 1}/{len(variant_ids)})\n\n"
        f"Отправьте фото или напишите «пропустить».\n"
        f"Покупатели увидят его при выборе этой пары размер/цвет.",
        reply_markup=main_menu(cart.is_admin(user_id), count),
        user_message_id=user_message_id,
    )


def _advance_variant_photo(
    bot, chat_id: int, user_id: int, photo_id: str | None = None, user_message_id: int | None = None
) -> None:
    prev = state.get_state(user_id)
    if photo_id is not None:
        variant_id = prev["variant_ids"][prev["variant_index"]]
        db.set_variant_photo(variant_id, photo_id)
    state.set_state(
        user_id,
        "adm_variant_photos",
        product_id=prev["product_id"],
        product_name=prev["product_name"],
        variant_ids=prev["variant_ids"],
        variant_index=prev["variant_index"] + 1,
    )
    _prompt_variant_photo(bot, chat_id, user_id, user_message_id=user_message_id)


def _prompt_draft_step(
    bot,
    chat_id: int,
    user_id: int,
    step: str,
    draft: dict,
    extra: str = "",
    user_message_id: int | None = None,
):
    prompts = {
        "name": ("Введите <b>название</b> товара:", "category"),
        "description": ("Введите <b>описание</b> модели:", "name"),
        "price": ("Введите <b>цену</b> (например 4990):", "description"),
        "variants": (VARIANTS_HELP, "price"),
    }
    text, back = prompts[step]
    if extra:
        text = f"{extra}\n\n{text}"
    if draft.get("name") and step != "name":
        text = f"{draft_summary(draft)}\n\n{text}"
    send_step(
        bot,
        chat_id,
        user_id,
        text,
        reply_markup=admin_draft_back_kb(back),
        user_message_id=user_message_id,
    )


def register(bot):
    @bot.callback_query_handler(func=lambda c: c.data == "adm:close")
    def adm_close(call):
        state.clear_state(call.from_user.id)
        try:
            bot.delete_message(call.message.chat.id, call.message.message_id)
        except Exception:
            pass
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data == "adm:menu")
    def adm_menu(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        state.clear_state(call.from_user.id)
        admin_edit_or_replace(
            bot,
            call,
            _admin_panel_text(),
            admin_menu_kb(db.count_all_preorders()),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data == "adm:preorders")
    def adm_preorders(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        preorders = db.get_all_active_preorders()
        admin_edit_or_replace(
            bot,
            call,
            format_admin_preorders_text(preorders),
            admin_preorders_kb(preorders),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:preord:"))
    def adm_preorder_detail(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        _, _, user_id, variant_id = call.data.split(":")
        user_id, variant_id = int(user_id), int(variant_id)
        item = db.get_preorder_detail(user_id, variant_id)
        if not item:
            bot.answer_callback_query(call.id, "Подписка не найдена.", show_alert=True)
            return
        admin_edit_or_replace(
            bot,
            call,
            format_admin_preorder_detail(item),
            admin_preorder_detail_kb(user_id, variant_id, item["product_id"]),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data == "adm:products")
    def adm_products(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        admin_edit_or_replace(bot, call, "📦 <b>Товары</b>\n\nВыберите категорию:",
            admin_product_categories_kb(_category_counts()),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:prodcat:"))
    def adm_products_by_category(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        category = call.data.split(":", 2)[2]
        products = db.get_products_by_category(category)
        label = category_title(category)
        admin_edit_or_replace(
            bot,
            call,
            f"📦 <b>{label}</b>\n\nВыберите товар:",
            admin_products_kb(products),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:stockcat:"))
    def adm_stock_by_category(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        category = call.data.split(":", 2)[2]
        products = db.get_products_by_category(category)
        label = category_title(category)
        if products:
            text = f"📊 <b>Остатки: {label}</b>\n\nВыберите товар:"
        else:
            text = f"📊 <b>Остатки: {label}</b>\n\nТоваров в этой категории пока нет."
        admin_edit_or_replace(bot, call, text, admin_stock_products_kb(products, category))
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(
        func=lambda c: c.data.startswith("adm:prod:")
        and not c.data.startswith("adm:prodcat:")
    )
    def adm_product(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        product = db.get_product(product_id)
        if not product:
            bot.answer_callback_query(call.id, "Товар не найден.", show_alert=True)
            return
        variants = db.get_variants(product_id)
        sizes = ", ".join(sorted({v["size"] for v in variants})) or "—"
        photo_count = db.count_variant_photos(product_id)
        total_variants = len(variants)
        photo_status = f"✅ {photo_count}/{total_variants} вариант(ов)" if photo_count else "❌ нет фото по вариантам"
        if product["photo_file_id"]:
            photo_status += ", общее ✅"
        pre_count = db.count_product_preorders(product_id)
        pre_line = f"\n⏳ Активных предзаказов: {pre_count}" if pre_count else ""
        admin_edit_or_replace(
            bot,
            call,
            f"<b>{product['name']}</b>\n"
            f"Категория: {CATEGORIES.get(product['category'], product['category'])}\n"
            f"Цена: {product['price']:.0f} ₽\n"
            f"Фото: {photo_status}\n"
            f"Размерная сетка: {sizes}\n"
            f"Остаток всего: {sum(v['quantity'] for v in variants)} шт.{pre_line}",
            admin_product_kb(product_id, product["category"]),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data == "adm:add_product")
    def adm_add_product_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        state.set_state(call.from_user.id, "adm_draft_category", draft=empty_draft())
        admin_edit_or_replace(bot, call, "➕ <b>Новый товар</b>\n\nВыберите категорию:",
            admin_categories_kb("adm:newcat"),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data == "adm:draft_cancel")
    def adm_draft_cancel(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        state.clear_state(call.from_user.id)
        admin_edit_or_replace(bot, call, "⚙️ <b>Панель продавца</b>\n\nДобавление отменено.",
            admin_menu_kb(),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:draft_back:"))
    def adm_draft_back(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        target = call.data.split(":")[2]
        prev = state.get_state(call.from_user.id)
        draft = prev.get("draft", empty_draft())
        if target == "category":
            state.set_state(call.from_user.id, "adm_draft_category", draft=draft)
            admin_edit_or_replace(bot, call, "➕ <b>Новый товар</b>\n\nВыберите категорию:",
                admin_categories_kb("adm:newcat"),
            )
        else:
            state.set_state(call.from_user.id, f"adm_draft_{target}", draft=draft)
            _prompt_draft_step(bot, call.message.chat.id, call.from_user.id, target, draft)
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:newcat:"))
    def adm_add_product_category(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        category = call.data.split(":", 2)[2]
        prev = state.get_state(call.from_user.id)
        draft = prev.get("draft", empty_draft())
        draft["category"] = category
        state.set_state(call.from_user.id, "adm_draft_name", draft=draft)
        safe_delete(bot, call.message.chat.id, call.message.message_id)
        _prompt_draft_step(
            bot,
            call.message.chat.id,
            call.from_user.id,
            "name",
            draft,
            extra=f"Категория: <b>{category_title(category)}</b>",
        )
        bot.answer_callback_query(call.id)

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "adm_draft_name")
    def adm_draft_name(message):
        prev = state.get_state(message.from_user.id)
        draft = prev.get("draft", empty_draft())
        draft["name"] = message.text.strip()
        state.set_state(message.from_user.id, "adm_draft_description", draft=draft)
        _prompt_draft_step(
            bot, message.chat.id, message.from_user.id, "description", draft,
            user_message_id=message.message_id,
        )

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "adm_draft_description")
    def adm_draft_description(message):
        prev = state.get_state(message.from_user.id)
        draft = prev.get("draft", empty_draft())
        draft["description"] = message.text.strip()
        state.set_state(message.from_user.id, "adm_draft_price", draft=draft)
        _prompt_draft_step(
            bot, message.chat.id, message.from_user.id, "price", draft,
            user_message_id=message.message_id,
        )

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "adm_draft_price")
    def adm_draft_price(message):
        try:
            price = float(message.text.replace(",", ".").strip())
        except ValueError:
            send_step(
                bot,
                message.chat.id,
                message.from_user.id,
                "Введите корректную цену, например 4990",
                reply_markup=admin_draft_back_kb("description"),
                user_message_id=message.message_id,
            )
            return
        prev = state.get_state(message.from_user.id)
        draft = prev.get("draft", empty_draft())
        draft["price"] = price
        state.set_state(message.from_user.id, "adm_draft_variants", draft=draft)
        _prompt_draft_step(
            bot, message.chat.id, message.from_user.id, "variants", draft,
            user_message_id=message.message_id,
        )

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "adm_draft_variants")
    def adm_draft_variants(message):
        prev = state.get_state(message.from_user.id)
        draft = prev.get("draft", empty_draft())
        variants, errors = parse_variant_lines(message.text)
        if errors:
            send_step(
                bot,
                message.chat.id,
                message.from_user.id,
                "❌ Ошибки в списке:\n" + "\n".join(f"• {e}" for e in errors) + f"\n\n{VARIANTS_HELP}",
                reply_markup=admin_draft_back_kb("price"),
                user_message_id=message.message_id,
            )
            return
        if not variants:
            send_step(
                bot,
                message.chat.id,
                message.from_user.id,
                "Добавьте хотя бы один вариант.\n\n" + VARIANTS_HELP,
                reply_markup=admin_draft_back_kb("price"),
                user_message_id=message.message_id,
            )
            return
        draft["variants"] = variants
        state.set_state(message.from_user.id, "adm_draft_confirm", draft=draft)
        send_step(
            bot,
            message.chat.id,
            message.from_user.id,
            f"{draft_summary(draft)}\n\n{variants_preview(variants)}\n\n"
            f"Проверьте данные и сохраните товар:",
            reply_markup=admin_draft_confirm_kb(),
            user_message_id=message.message_id,
        )

    @bot.callback_query_handler(func=lambda c: c.data == "adm:draft_save")
    def adm_draft_save(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        prev = state.get_state(call.from_user.id)
        draft = prev.get("draft", empty_draft())
        if not draft.get("variants"):
            bot.answer_callback_query(call.id, "Нет вариантов для сохранения.", show_alert=True)
            return
        product_id = db.add_product(
            draft["category"], draft["name"], draft["description"], draft["price"]
        )
        db.add_variants_bulk_new_product(product_id, draft["variants"])
        safe_delete(bot, call.message.chat.id, call.message.message_id)
        _go_to_photo_step(bot, call.message.chat.id, call.from_user.id, product_id, draft["name"])
        bot.answer_callback_query(call.id, "Товар сохранён в базе")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:bulk_var:"))
    def adm_bulk_var_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        state.set_state(call.from_user.id, "adm_bulk_var", product_id=product_id)
        send_step(
            bot,
            call.message.chat.id,
            call.from_user.id,
            VARIANTS_HELP + "\n\nНовые строки добавятся к товару.",
        )
        bot.answer_callback_query(call.id)

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "adm_bulk_var")
    def adm_bulk_var_save(message):
        prev = state.get_state(message.from_user.id)
        product_id = prev["product_id"]
        variants, errors = parse_variant_lines(message.text)
        if errors:
            send_step(
                bot,
                message.chat.id,
                message.from_user.id,
                "❌ Ошибки:\n" + "\n".join(f"• {e}" for e in errors),
                user_message_id=message.message_id,
            )
            return
        if not variants:
            send_step(
                bot,
                message.chat.id,
                message.from_user.id,
                "Список пуст. " + VARIANTS_HELP,
                user_message_id=message.message_id,
            )
            return
        restocks = db.add_variants_bulk(product_id, variants)
        send_restock_notifications_batch(bot, restocks)
        product = db.get_product(product_id)
        count = cart.total_quantity(cart.get_items(message.from_user.id))
        finish_step(
            bot,
            message.chat.id,
            message.from_user.id,
            f"✅ Добавлено {len(variants)} позиций к «{product['name']}».\n\n"
            f"{variants_preview(variants)}",
            reply_markup=main_menu(cart.is_admin(message.from_user.id), count),
            user_message_id=message.message_id,
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:del_prod:") and not c.data.startswith("adm:del_prod_ok:"))
    def adm_delete_product_ask(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        product = db.get_product(product_id)
        if not product:
            bot.answer_callback_query(call.id, "Товар не найден.", show_alert=True)
            return
        variants = db.get_variants(product_id)
        admin_edit_or_replace(bot, call, f"⚠️ <b>Удалить товар?</b>\n\n"
            f"<b>{product['name']}</b>\n"
            f"Позиций: {len(variants)}, остаток: {sum(v['quantity'] for v in variants)} шт.\n\n"
            f"Действие необратимо.",
            admin_delete_confirm_kb(product_id),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:del_prod_ok:"))
    def adm_delete_product_confirm(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        product = db.get_product(product_id)
        if not product:
            bot.answer_callback_query(call.id, "Товар не найден.", show_alert=True)
            return
        category = product["category"]
        name = product["name"]
        db.delete_product(product_id)
        admin_edit_or_replace(bot, call, f"🗑 Товар «{name}» удалён из базы.",
            admin_product_categories_kb(_category_counts()),
        )
        bot.answer_callback_query(call.id, "Удалено")

    @bot.callback_query_handler(func=lambda c: c.data in ("adm:sizes", "adm:stock"))
    def adm_sizes_or_stock(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        if call.data == "adm:stock":
            title = "📊 <b>Остатки</b>"
            kb = admin_product_categories_kb(
                _category_counts(),
                category_prefix="adm:stockcat",
                back_callback="adm:menu",
            )
        else:
            title = "📐 <b>Размерная сетка</b>"
            kb = admin_product_categories_kb(_category_counts())
        admin_edit_or_replace(
            bot,
            call,
            f"{title}\n\nВыберите категорию:",
            kb,
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:add_var:"))
    def adm_add_variant_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        state.set_state(call.from_user.id, "adm_bulk_var", product_id=product_id)
        bot.send_message(call.message.chat.id, VARIANTS_HELP)
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:var_stock:"))
    def adm_var_stock(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        product = db.get_product(product_id)
        variants = db.get_variants(product_id)
        admin_edit_or_replace(bot, call, f"📊 <b>Остатки: {product['name']}</b>",
            admin_variants_kb(product_id, variants),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:edit_var:"))
    def adm_edit_variant(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        variant_id = int(call.data.split(":")[2])
        variant = db.get_variant(variant_id)
        expected = variant["expected"]
        admin_edit_or_replace(
            bot,
            call,
            _format_variant_admin_text(variant_id, variant, expected),
            admin_variant_kb(variant_id, variant["product_id"], expected),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:expect:"))
    def adm_toggle_expected(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        variant_id = int(call.data.split(":")[2])
        variant = db.get_variant(variant_id)
        if not variant:
            bot.answer_callback_query(call.id, "Вариант не найден.", show_alert=True)
            return
        new_expected = db.toggle_variant_expected(variant_id)
        admin_edit_or_replace(
            bot,
            call,
            _format_variant_admin_text(variant_id, variant, new_expected),
            admin_variant_kb(variant_id, variant["product_id"], new_expected),
        )
        hint = "включено" if new_expected else "выключено"
        bot.answer_callback_query(call.id, f"Ожидание поступления {hint}")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:set_qty:"))
    def adm_set_qty_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        variant_id = int(call.data.split(":")[2])
        state.set_state(call.from_user.id, "adm_set_qty", variant_id=variant_id)
        send_step(bot, call.message.chat.id, call.from_user.id, "Введите новый остаток (целое число):")
        bot.answer_callback_query(call.id)

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "adm_set_qty")
    def adm_set_qty_value(message):
        try:
            quantity = int(message.text.strip())
            if quantity < 0:
                raise ValueError
        except ValueError:
            send_step(
                bot,
                message.chat.id,
                message.from_user.id,
                "Введите целое число ≥ 0",
                user_message_id=message.message_id,
            )
            return
        prev = state.get_state(message.from_user.id)
        notify_users = db.set_variant_quantity(prev["variant_id"], quantity)
        send_restock_notifications(bot, prev["variant_id"], notify_users)
        count = cart.total_quantity(cart.get_items(message.from_user.id))
        finish_step(
            bot,
            message.chat.id,
            message.from_user.id,
            f"✅ Остаток обновлён: {quantity} шт.",
            reply_markup=main_menu(cart.is_admin(message.from_user.id), count),
            user_message_id=message.message_id,
        )

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:del_var:"))
    def adm_del_variant(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        variant_id = int(call.data.split(":")[2])
        variant = db.get_variant(variant_id)
        product_id = variant["product_id"]
        db.delete_variant(variant_id)
        variants = db.get_variants(product_id)
        product = db.get_product(product_id)
        admin_edit_or_replace(bot, call, f"📊 <b>Остатки: {product['name']}</b>\n\nВариант удалён.",
            admin_variants_kb(product_id, variants),
        )
        bot.answer_callback_query(call.id, "Удалено")

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:price:"))
    def adm_price_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        state.set_state(call.from_user.id, "adm_set_price", product_id=product_id)
        send_step(bot, call.message.chat.id, call.from_user.id, "Введите новую цену:")
        bot.answer_callback_query(call.id)

    @bot.message_handler(func=lambda m: state.get_step(m.from_user.id) == "adm_set_price")
    def adm_price_value(message):
        try:
            price = float(message.text.replace(",", ".").strip())
        except ValueError:
            send_step(
                bot,
                message.chat.id,
                message.from_user.id,
                "Введите корректную цену",
                user_message_id=message.message_id,
            )
            return
        prev = state.get_state(message.from_user.id)
        db.update_product_price(prev["product_id"], price)
        count = cart.total_quantity(cart.get_items(message.from_user.id))
        finish_step(
            bot,
            message.chat.id,
            message.from_user.id,
            f"✅ Цена обновлена: {price:.0f} ₽",
            reply_markup=main_menu(cart.is_admin(message.from_user.id), count),
            user_message_id=message.message_id,
        )

    @bot.callback_query_handler(
        func=lambda c: c.data.startswith("adm:photo:")
        and not c.data.startswith("adm:photo_var:")
        and not c.data.startswith("adm:photo_all:")
    )
    def adm_photo_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        product = db.get_product(product_id)
        if not product:
            bot.answer_callback_query(call.id, "Товар не найден.", show_alert=True)
            return
        variants = db.get_variants(product_id)
        admin_edit_or_replace(bot, call, f"📷 <b>Фото: {product['name']}</b>\n\n"
            f"Выберите вариант (размер / цвет) или загрузите общее фото товара:",
            admin_photo_menu_kb(product_id, variants),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:photo_var:"))
    def adm_photo_variant_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        variant_id = int(call.data.split(":")[2])
        variant = db.get_variant(variant_id)
        if not variant:
            bot.answer_callback_query(call.id, "Вариант не найден.", show_alert=True)
            return
        state.set_state(call.from_user.id, "adm_set_variant_photo", variant_id=variant_id)
        send_step(
            bot,
            call.message.chat.id,
            call.from_user.id,
            f"📷 Отправьте фото для <b>{variant['size']} / {variant['color']}</b>.",
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:photo_all:"))
    def adm_photo_all_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        product_id = int(call.data.split(":")[2])
        state.set_state(call.from_user.id, "adm_set_photo", product_id=product_id)
        send_step(
            bot,
            call.message.chat.id,
            call.from_user.id,
            "📷 Отправьте общее фото товара (показывается, если нет фото для выбранного варианта).",
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:var_photo:"))
    def adm_var_photo_start(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        variant_id = int(call.data.split(":")[2])
        variant = db.get_variant(variant_id)
        if not variant:
            bot.answer_callback_query(call.id, "Вариант не найден.", show_alert=True)
            return
        state.set_state(call.from_user.id, "adm_set_variant_photo", variant_id=variant_id)
        send_step(
            bot,
            call.message.chat.id,
            call.from_user.id,
            f"📷 Отправьте фото для <b>{variant['size']} / {variant['color']}</b>.",
        )
        bot.answer_callback_query(call.id)

    @bot.message_handler(
        content_types=["photo"],
        func=lambda m: state.get_step(m.from_user.id) == "adm_variant_photos",
    )
    def adm_save_variant_photo_batch(message):
        photo_id = message.photo[-1].file_id
        _advance_variant_photo(
            bot, message.chat.id, message.from_user.id, photo_id,
            user_message_id=message.message_id,
        )

    @bot.message_handler(
        func=lambda m: state.get_step(m.from_user.id) == "adm_variant_photos"
        and m.content_type == "text"
        and m.text.strip().lower() in ("пропустить", "skip", "-"),
    )
    def adm_skip_variant_photo_batch(message):
        _advance_variant_photo(
            bot, message.chat.id, message.from_user.id,
            user_message_id=message.message_id,
        )

    @bot.message_handler(
        content_types=["photo"],
        func=lambda m: state.get_step(m.from_user.id) == "adm_set_variant_photo",
    )
    def adm_save_variant_photo(message):
        prev = state.get_state(message.from_user.id)
        photo_id = message.photo[-1].file_id
        variant = db.get_variant(prev["variant_id"])
        db.set_variant_photo(prev["variant_id"], photo_id)
        count = cart.total_quantity(cart.get_items(message.from_user.id))
        finish_step(
            bot,
            message.chat.id,
            message.from_user.id,
            f"✅ Фото для {variant['size']} / {variant['color']} сохранено.",
            reply_markup=main_menu(cart.is_admin(message.from_user.id), count),
            user_message_id=message.message_id,
        )

    @bot.message_handler(
        content_types=["photo"],
        func=lambda m: state.get_step(m.from_user.id) == "adm_set_photo",
    )
    def adm_save_photo(message):
        prev = state.get_state(message.from_user.id)
        photo_id = message.photo[-1].file_id
        db.update_product_photo(prev["product_id"], photo_id)
        count = cart.total_quantity(cart.get_items(message.from_user.id))
        finish_step(
            bot,
            message.chat.id,
            message.from_user.id,
            "✅ Общее фото товара сохранено.",
            reply_markup=main_menu(cart.is_admin(message.from_user.id), count),
            user_message_id=message.message_id,
        )

    @bot.message_handler(
        func=lambda m: state.get_step(m.from_user.id) == "adm_set_photo"
        and m.content_type == "text"
        and m.text.strip().lower() in ("пропустить", "skip", "-"),
    )
    def adm_skip_photo(message):
        count = cart.total_quantity(cart.get_items(message.from_user.id))
        finish_step(
            bot,
            message.chat.id,
            message.from_user.id,
            "Фото пропущено. Вы можете добавить его позже в карточке товара.",
            reply_markup=main_menu(cart.is_admin(message.from_user.id), count),
            user_message_id=message.message_id,
        )

    @bot.callback_query_handler(func=lambda c: c.data == "adm:orders")
    def adm_orders(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        orders = db.get_recent_orders()
        admin_edit_or_replace(bot, call, "📋 <b>Заказы</b>\n\nВыберите заказ для просмотра:",
            admin_orders_kb(orders),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:order:"))
    def adm_order_detail(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        order_id = int(call.data.split(":")[2])
        order = db.get_order(order_id)
        if not order:
            bot.answer_callback_query(call.id, "Заказ не найден.", show_alert=True)
            return
        items = db.get_order_items(order_id)
        admin_edit_or_replace(bot, call, _format_order(order, items),
            admin_order_kb(order_id, order["status"]),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:ost:"))
    def adm_order_status(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        _, _, order_id, status = call.data.split(":")
        order_id = int(order_id)
        db.update_order_status(order_id, status)
        order = db.get_order(order_id)
        items = db.get_order_items(order_id)
        admin_edit_or_replace(bot, call, _format_order(order, items),
            admin_order_kb(order_id, status),
        )
        bot.answer_callback_query(call.id, "Статус обновлён")

    @bot.callback_query_handler(func=lambda c: c.data == "adm:movements")
    def adm_movements(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        admin_edit_or_replace(bot, call, _format_movements_summary(),
            admin_movements_menu_kb(),
        )
        bot.answer_callback_query(call.id)

    @bot.callback_query_handler(func=lambda c: c.data.startswith("adm:mov:"))
    def adm_movements_filter(call):
        if not cart.is_admin(call.from_user.id):
            bot.answer_callback_query(call.id, "Нет доступа.", show_alert=True)
            return
        filter_key = call.data.split(":")[2]
        reason = None if filter_key == "all" else filter_key
        log_rows = db.get_stock_log(reason_filter=reason)
        from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup

        kb = InlineKeyboardMarkup()
        kb.row(InlineKeyboardButton("◀️ К разделам", callback_data="adm:movements"))
        kb.row(InlineKeyboardButton("🔄 Обновить", callback_data=call.data))
        admin_edit_or_replace(bot, call, _format_movements(log_rows, filter_key),
            kb,
        )
        bot.answer_callback_query(call.id)
