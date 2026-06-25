import db
from config import CATEGORIES


def format_product_text(product, variants=None, extra: str = "") -> str:
    variants = variants if variants is not None else db.get_variants(product["id"])
    in_stock = [v for v in variants if v["quantity"] > 0]
    expected = [v for v in variants if v["quantity"] <= 0 and v["expected"]]
    lines = [
        f"<b>{product['name']}</b>",
        "",
        product["description"],
        "",
        f"💰 Цена: <b>{product['price']:.0f} ₽</b>",
    ]
    if in_stock:
        lines.append("")
        lines.append("📐 <b>В наличии:</b>")
        for v in in_stock:
            lines.append(f"• {v['size']} / {v['color']} — {v['quantity']} шт.")
    if expected:
        lines.append("")
        lines.append("⏳ <b>Ожидается поступление</b> (можно оформить предзаказ):")
        for v in expected:
            lines.append(f"• {v['size']} / {v['color']}")
    if in_stock:
        lines.append("")
        lines.append("👇 Выберите размер и цвет:")
    elif expected:
        lines.append("")
        lines.append("👇 Нажмите «предзаказ» — сообщим, когда товар поступит.")
    else:
        lines.append("")
        lines.append("❌ Сейчас нет в наличии.")
    text = "\n".join(lines)
    if extra:
        text = f"{extra}\n\n{text}"
    return text


def format_variant_text(product, variant) -> str:
    return (
        f"<b>{product['name']}</b>\n"
        f"Размер: {variant['size']}\n"
        f"Цвет: {variant['color']}\n"
        f"В наличии: {variant['quantity']} шт.\n\n"
        f"Выберите количество:"
    )


def admin_panel_text() -> str:
    count = db.count_all_preorders()
    pre_line = f"\n⏳ Активных предзаказов: <b>{count}</b>" if count else ""
    return (
        "⚙️ <b>Панель продавца</b>\n\n"
        "Управление товарами, фото, остатками и заказами."
        f"{pre_line}\n\n"
        "💡 <b>Предзаказ:</b> включите «📅 Ожидается поступление» у варианта "
        "с нулевым остатком — клиенты увидят кнопку предзаказа и пункт "
        "«⏳ Предзаказ» в меню. Вы получите уведомление о каждой подписке."
    )


def _admin_customer_short(item) -> str:
    parts = []
    if item["customer_name"]:
        parts.append(item["customer_name"])
    if item["username"]:
        parts.append(f"@{item['username']}")
    if item["phone"]:
        parts.append(item["phone"])
    if not parts:
        parts.append(f"id {item['user_id']}")
    return " · ".join(parts)


def format_admin_preorders_text(preorders) -> str:
    if not preorders:
        return (
            "⏳ <b>Предзаказы клиентов</b>\n\n"
            "Активных подписок пока нет.\n\n"
            "💡 Чтобы покупатели могли оформить предзаказ:\n"
            "1. Товар → <b>📊 Остатки вариантов</b> → нужная позиция\n"
            "2. Нажмите <b>📅 Ожидается поступление</b> (при остатке 0)\n"
            "3. У клиентов появится кнопка «🔔 … — предзаказ» и пункт "
            "«⏳ Предзаказ» в меню"
        )
    lines = [f"⏳ <b>Предзаказы клиентов ({len(preorders)})</b>", ""]
    for i, item in enumerate(preorders, 1):
        stock = "✅ уже в наличии" if item["quantity"] > 0 else "⏳ ждёт поступление"
        lines.append(
            f"{i}. <b>{item['product_name']}</b>\n"
            f"   {item['size']} / {item['color']} — {item['price']:.0f} ₽\n"
            f"   👤 {_admin_customer_short(item)}\n"
            f"   📅 {item['created_at']} — {stock}"
        )
    lines.append("")
    lines.append("👇 Нажмите на позицию для подробностей и перехода к товару.")
    return "\n".join(lines)


def format_admin_preorder_detail(item) -> str:
    if item["quantity"] > 0:
        stock = "✅ Товар уже в наличии — клиенту придёт уведомление автоматически."
    elif item["expected"]:
        stock = "⏳ Клиент ждёт поступления (вариант отмечен «ожидается»)."
    else:
        stock = "⚠️ Вариант без ожидания поступления — проверьте настройки."
    return (
        "⏳ <b>Предзаказ — подробности</b>\n\n"
        f"<b>{item['product_name']}</b>\n"
        f"{item['size']} / {item['color']}\n"
        f"Цена: {item['price']:.0f} ₽\n\n"
        "<b>Клиент:</b>\n"
        f"👤 {item['customer_name'] or '—'}\n"
        f"📞 {item['phone'] or '—'}\n"
        f"📍 {item['address'] or '—'}\n"
        f"Telegram: @{item['username'] or '—'} (id: {item['user_id']})\n\n"
        f"📅 Подписка: {item['created_at']}\n"
        f"📦 {stock}"
    )


def format_preorders_text(preorders) -> str:
    if not preorders:
        return (
            "⏳ <b>Предзаказ</b>\n\n"
            "У вас пока нет активных подписок.\n\n"
            "Чтобы оформить предзаказ:\n"
            "1. Откройте <b>📂 Каталог</b>\n"
            "2. Выберите товар с пометкой «скоро» или кнопкой «🔔 … — предзаказ»\n"
            "3. Нажмите на нужный размер и цвет\n\n"
            "Мы сообщим, когда товар поступит на склад."
        )
    lines = ["⏳ <b>Ваши предзаказы</b>", ""]
    for item in preorders:
        status = "✅ в наличии — можно заказать!" if item["quantity"] > 0 else "⏳ ожидаем поступление"
        lines.append(
            f"• <b>{item['product_name']}</b>\n"
            f"  {item['size']} / {item['color']} — {item['price']:.0f} ₽ — {status}"
        )
    lines.append("")
    lines.append("👇 Нажмите на позицию, чтобы открыть товар. ❌ — отписаться.")
    return "\n".join(lines)


def category_title(category: str) -> str:
    return CATEGORIES.get(category, category)
