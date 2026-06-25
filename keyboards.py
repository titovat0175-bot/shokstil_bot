import db
from telebot.types import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from config import CATEGORIES


def cart_button_label(count: int = 0) -> str:
    return f"🧺 Корзина ({count})" if count > 0 else "🧺 Корзина"


def preorder_button_label(count: int = 0) -> str:
    return f"⏳ Предзаказ ({count})" if count > 0 else "⏳ Предзаказ"


def main_menu(is_admin: bool = False, cart_count: int = 0, preorder_count: int = 0) -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardMarkup(resize_keyboard=True)
    kb.row(KeyboardButton("📂 Каталог"), KeyboardButton(cart_button_label(cart_count)))
    kb.row(KeyboardButton(preorder_button_label(preorder_count)), KeyboardButton("🛒 Как сделать заказ"))
    kb.row(KeyboardButton("📞 Контакты"))
    if is_admin:
        kb.row(KeyboardButton("⚙️ Панель продавца"))
    return kb


def _inline(rows):
    kb = InlineKeyboardMarkup()
    for row in rows:
        kb.row(*row)
    return kb


def categories_kb() -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(label, callback_data=f"cat:{key}")]
        for key, label in CATEGORIES.items()
    ]
    rows.append([InlineKeyboardButton("◀️ В меню", callback_data="back:main")])
    return _inline(rows)


def products_kb(products, category: str) -> InlineKeyboardMarkup:
    rows = []
    for p in products:
        stock = p["total_stock"]
        photo = "📷 " if p["has_photo"] else ""
        if stock > 0:
            suffix = ""
        elif p["expected_count"] > 0:
            suffix = " (скоро)"
        else:
            suffix = " (нет в наличии)"
        rows.append(
            [
                InlineKeyboardButton(
                    f"{photo}{p['name']} — {p['price']:.0f} ₽{suffix}",
                    callback_data=f"prod:{p['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("◀️ К категориям", callback_data="catalog")])
    return _inline(rows)


def product_kb(product_id: int, variants, user_id: int | None = None) -> InlineKeyboardMarkup:
    rows = []
    for v in variants:
        if v["quantity"] > 0:
            rows.append(
                [
                    InlineKeyboardButton(
                        f"{v['size']} / {v['color']} — {v['quantity']} шт.",
                        callback_data=f"var:{v['id']}",
                    )
                ]
            )
        elif v["expected"]:
            label = f"🔔 {v['size']} / {v['color']} — предзаказ"
            if user_id and db.has_preorder(user_id, v["id"]):
                label = f"✅ {v['size']} / {v['color']} — вы подписаны"
            rows.append(
                [
                    InlineKeyboardButton(
                        label,
                        callback_data=f"preord:{v['id']}",
                    )
                ]
            )
    rows.append([InlineKeyboardButton("◀️ Назад", callback_data=f"back_cat:{product_id}")])
    return _inline(rows)


def preorders_kb(preorders) -> InlineKeyboardMarkup:
    rows = []
    for item in preorders:
        label = f"{item['product_name']} — {item['size']} / {item['color']}"
        if item["quantity"] > 0:
            rows.append(
                [
                    InlineKeyboardButton(
                        f"✅ {label} — в наличии!",
                        callback_data=f"prod:{item['product_id']}",
                    )
                ]
            )
        else:
            rows.append(
                [
                    InlineKeyboardButton(
                        f"⏳ {label}",
                        callback_data=f"prod:{item['product_id']}",
                    ),
                    InlineKeyboardButton("❌", callback_data=f"preord_cancel:{item['variant_id']}"),
                ]
            )
    rows.append([InlineKeyboardButton("📂 Каталог", callback_data="catalog")])
    return _inline(rows)


def variant_qty_kb(variant_id: int, max_qty: int) -> InlineKeyboardMarkup:
    options = [1, 2, 3, 5]
    row = [
        InlineKeyboardButton(str(n), callback_data=f"qty:{variant_id}:{n}")
        for n in options
        if n <= max_qty
    ]
    rows = [row] if row else []
    rows.append([InlineKeyboardButton("◀️ Отмена", callback_data="catalog")])
    return _inline(rows)


def cart_kb(has_items: bool) -> InlineKeyboardMarkup:
    rows = []
    if has_items:
        rows.append([InlineKeyboardButton("✅ Оформить заказ", callback_data="checkout")])
        rows.append([InlineKeyboardButton("🗑 Очистить корзину", callback_data="clear_cart")])
    return _inline(rows)


def after_add_cart_kb() -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("🧺 Перейти в корзину", callback_data="open_cart")],
        [InlineKeyboardButton("📂 Продолжить покупки", callback_data="catalog")],
    ])


def checkout_saved_kb() -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("✅ Подтвердить заказ", callback_data="checkout:confirm")],
        [InlineKeyboardButton("✏️ Изменить данные", callback_data="checkout:edit")],
    ])


def contact_phone_kb() -> ReplyKeyboardMarkup:
    kb = ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=True)
    kb.row(KeyboardButton("📱 Отправить номер телефона", request_contact=True))
    return kb


def admin_menu_kb(preorder_count: int = 0) -> InlineKeyboardMarkup:
    pre_label = f"⏳ Предзаказы ({preorder_count})" if preorder_count else "⏳ Предзаказы"
    return _inline([
        [InlineKeyboardButton("📦 Все товары", callback_data="adm:products")],
        [InlineKeyboardButton("➕ Добавить товар", callback_data="adm:add_product")],
        [InlineKeyboardButton("📋 Заказы", callback_data="adm:orders")],
        [InlineKeyboardButton(pre_label, callback_data="adm:preorders")],
        [InlineKeyboardButton("📈 Движение товара", callback_data="adm:movements")],
        [InlineKeyboardButton("📐 Размерная сетка", callback_data="adm:sizes")],
        [InlineKeyboardButton("📊 Остатки", callback_data="adm:stock")],
        [InlineKeyboardButton("◀️ Закрыть", callback_data="adm:close")],
    ])


def admin_preorders_kb(preorders) -> InlineKeyboardMarkup:
    rows = []
    for item in preorders[:15]:
        name = item["customer_name"] or (f"@{item['username']}" if item["username"] else f"id {item['user_id']}")
        if len(name) > 22:
            name = name[:20] + "…"
        label = f"👤 {name} — {item['size']}/{item['color']}"
        rows.append(
            [
                InlineKeyboardButton(
                    label,
                    callback_data=f"adm:preord:{item['user_id']}:{item['variant_id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("◀️ Назад", callback_data="adm:menu")])
    return _inline(rows)


def admin_preorder_detail_kb(user_id: int, variant_id: int, product_id: int) -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("📦 К товару", callback_data=f"adm:prod:{product_id}")],
        [InlineKeyboardButton("📊 К варианту", callback_data=f"adm:edit_var:{variant_id}")],
        [InlineKeyboardButton("💬 Написать клиенту", url=f"tg://user?id={user_id}")],
        [InlineKeyboardButton("◀️ К списку", callback_data="adm:preorders")],
    ])


def admin_products_kb(products) -> InlineKeyboardMarkup:
    """Список товаров одной категории (без префикса категории)."""
    rows = [
        [
            InlineKeyboardButton(
                f"{p['name']} — {p['price']:.0f} ₽ ({p['total_stock']} шт.)",
                callback_data=f"adm:prod:{p['id']}",
            )
        ]
        for p in products
    ]
    if not rows:
        rows.append([InlineKeyboardButton("Товаров нет", callback_data="adm:products")])
    rows.append([InlineKeyboardButton("◀️ К категориям", callback_data="adm:products")])
    return _inline(rows)


def admin_product_categories_kb(
    counts: dict,
    *,
    category_prefix: str = "adm:prodcat",
    back_callback: str = "adm:menu",
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                f"{label} ({counts.get(key, 0)})",
                callback_data=f"{category_prefix}:{key}",
            )
        ]
        for key, label in CATEGORIES.items()
    ]
    rows.append([InlineKeyboardButton("◀️ Назад", callback_data=back_callback)])
    return _inline(rows)


def admin_stock_products_kb(products, category: str) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                f"{p['name']} — {p['total_stock']} шт.",
                callback_data=f"adm:var_stock:{p['id']}",
            )
        ]
        for p in products
    ]
    if not rows:
        rows.append([InlineKeyboardButton("Товаров нет", callback_data="adm:stock")])
    rows.append([InlineKeyboardButton("◀️ К категориям", callback_data="adm:stock")])
    return _inline(rows)


def admin_new_variant_kb(product_id: int) -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("✅ Готово → загрузить фото", callback_data=f"adm:new_done:{product_id}")],
        [InlineKeyboardButton("◀️ Назад", callback_data="adm:draft_back:price")],
        [InlineKeyboardButton("❌ Отмена", callback_data="adm:menu")],
    ])


def admin_draft_back_kb(back_to: str) -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("◀️ Назад", callback_data=f"adm:draft_back:{back_to}")],
        [InlineKeyboardButton("❌ Отменить добавление", callback_data="adm:draft_cancel")],
    ])


def admin_draft_confirm_kb() -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("✅ Сохранить товар", callback_data="adm:draft_save")],
        [InlineKeyboardButton("✏️ Изменить варианты", callback_data="adm:draft_back:variants")],
        [InlineKeyboardButton("◀️ Назад к цене", callback_data="adm:draft_back:price")],
        [InlineKeyboardButton("❌ Отменить", callback_data="adm:draft_cancel")],
    ])


def admin_movements_menu_kb() -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("📋 Все операции", callback_data="adm:mov:all")],
        [InlineKeyboardButton("📥 Поступления", callback_data="adm:mov:in")],
        [InlineKeyboardButton("📤 Продажи", callback_data="adm:mov:sale")],
        [InlineKeyboardButton("✏️ Корректировки", callback_data="adm:mov:adj")],
        [InlineKeyboardButton("◀️ Назад", callback_data="adm:menu")],
    ])


def admin_delete_product_kb(product_id: int, category: str) -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("🗑 Удалить товар", callback_data=f"adm:del_prod:{product_id}")],
        [InlineKeyboardButton("◀️ Назад", callback_data=f"adm:prodcat:{category}")],
    ])


def admin_delete_confirm_kb(product_id: int) -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("⚠️ Да, удалить", callback_data=f"adm:del_prod_ok:{product_id}")],
        [InlineKeyboardButton("◀️ Отмена", callback_data=f"adm:prod:{product_id}")],
    ])


def admin_product_kb(product_id: int, category: str) -> InlineKeyboardMarkup:
    return _inline([
        [InlineKeyboardButton("📷 Фото по вариантам", callback_data=f"adm:photo:{product_id}")],
        [InlineKeyboardButton("💰 Изменить цену", callback_data=f"adm:price:{product_id}")],
        [InlineKeyboardButton("📐 Добавить размер/цвет", callback_data=f"adm:bulk_var:{product_id}")],
        [InlineKeyboardButton("📊 Остатки вариантов", callback_data=f"adm:var_stock:{product_id}")],
        [InlineKeyboardButton("🗑 Удалить товар", callback_data=f"adm:del_prod:{product_id}")],
        [InlineKeyboardButton("◀️ Назад", callback_data=f"adm:prodcat:{category}")],
    ])


def admin_variants_kb(product_id: int, variants) -> InlineKeyboardMarkup:
    rows = []
    for v in variants:
        photo_mark = "📷 " if v["photo_file_id"] else ""
        if v["quantity"] > 0:
            label = f"{photo_mark}{v['size']} / {v['color']} — {v['quantity']} шт."
        elif v["expected"]:
            pre = db.count_preorders(v["id"])
            extra = f", {pre} предз." if pre else ""
            label = f"{photo_mark}{v['size']} / {v['color']} — ⏳ ожидается{extra}"
        else:
            label = f"{photo_mark}{v['size']} / {v['color']} — 0 шт."
        rows.append(
            [
                InlineKeyboardButton(
                    label,
                    callback_data=f"adm:edit_var:{v['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("➕ Добавить вариант", callback_data=f"adm:add_var:{product_id}")])
    rows.append([InlineKeyboardButton("◀️ Назад", callback_data=f"adm:prod:{product_id}")])
    return _inline(rows)


def admin_photo_menu_kb(product_id: int, variants) -> InlineKeyboardMarkup:
    rows = []
    for v in variants:
        mark = "✅ " if v["photo_file_id"] else ""
        rows.append(
            [
                InlineKeyboardButton(
                    f"{mark}📷 {v['size']} / {v['color']}",
                    callback_data=f"adm:photo_var:{v['id']}",
                )
            ]
        )
    rows.append([InlineKeyboardButton("📷 Общее фото товара", callback_data=f"adm:photo_all:{product_id}")])
    rows.append([InlineKeyboardButton("◀️ Назад", callback_data=f"adm:prod:{product_id}")])
    return _inline(rows)


def admin_variant_kb(variant_id: int, product_id: int, expected: int = 0) -> InlineKeyboardMarkup:
    expect_label = "⏸ Снять ожидание" if expected else "📅 Ожидается поступление"
    return _inline([
        [InlineKeyboardButton("✏️ Изменить остаток", callback_data=f"adm:set_qty:{variant_id}")],
        [InlineKeyboardButton("📷 Фото варианта", callback_data=f"adm:var_photo:{variant_id}")],
        [InlineKeyboardButton(expect_label, callback_data=f"adm:expect:{variant_id}")],
        [InlineKeyboardButton("🗑 Удалить вариант", callback_data=f"adm:del_var:{variant_id}")],
        [InlineKeyboardButton("◀️ Назад", callback_data=f"adm:var_stock:{product_id}")],
    ])


def admin_categories_kb(prefix: str) -> InlineKeyboardMarkup:
    rows = [
        [InlineKeyboardButton(label, callback_data=f"{prefix}:{key}")]
        for key, label in CATEGORIES.items()
    ]
    rows.append([InlineKeyboardButton("◀️ Отмена", callback_data="adm:menu")])
    return _inline(rows)


ORDER_STATUS_LABELS = {
    "new": "🆕 Новый",
    "confirmed": "✅ Подтверждён",
    "shipped": "📦 Отправлен",
    "done": "✔️ Выполнен",
    "cancelled": "❌ Отменён",
}


def admin_orders_kb(orders) -> InlineKeyboardMarkup:
    rows = []
    for o in orders:
        status = ORDER_STATUS_LABELS.get(o["status"], o["status"])
        rows.append(
            [
                InlineKeyboardButton(
                    f"№{o['id']} — {o['total']:.0f} ₽ — {status}",
                    callback_data=f"adm:order:{o['id']}",
                )
            ]
        )
    if not rows:
        rows.append([InlineKeyboardButton("Заказов пока нет", callback_data="adm:menu")])
    rows.append([InlineKeyboardButton("◀️ Назад", callback_data="adm:menu")])
    return _inline(rows)


def admin_order_kb(order_id: int, status: str) -> InlineKeyboardMarkup:
    rows = []
    if status == "new":
        rows.append([InlineKeyboardButton("✅ Подтвердить", callback_data=f"adm:ost:{order_id}:confirmed")])
    if status in ("new", "confirmed"):
        rows.append([InlineKeyboardButton("📦 Отправлен", callback_data=f"adm:ost:{order_id}:shipped")])
    if status in ("new", "confirmed", "shipped"):
        rows.append([InlineKeyboardButton("✔️ Выполнен", callback_data=f"adm:ost:{order_id}:done")])
    if status != "cancelled" and status != "done":
        rows.append([InlineKeyboardButton("❌ Отменить", callback_data=f"adm:ost:{order_id}:cancelled")])
    rows.append([InlineKeyboardButton("◀️ К заказам", callback_data="adm:orders")])
    return _inline(rows)
