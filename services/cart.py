from config import ADMIN_IDS

_carts: dict[int, list[dict]] = {}


def get_items(user_id: int) -> list[dict]:
    return _carts.setdefault(user_id, [])


def add_item(user_id: int, item: dict) -> None:
    items = get_items(user_id)
    for existing in items:
        if existing["variant_id"] == item["variant_id"]:
            existing["quantity"] += item["quantity"]
            return
    items.append(item)


def clear(user_id: int) -> None:
    _carts[user_id] = []


def total_price(items: list[dict]) -> float:
    return sum(i["price"] * i["quantity"] for i in items)


def total_quantity(items: list[dict]) -> int:
    return sum(i["quantity"] for i in items)


def format_cart(items: list[dict]) -> str:
    if not items:
        return "🧺 Корзина пуста."
    lines = ["🧺 <b>Ваша корзина</b>\n"]
    for i, item in enumerate(items, 1):
        subtotal = item["price"] * item["quantity"]
        lines.append(
            f"{i}. <b>{item['product_name']}</b>\n"
            f"   {item['size']} / {item['color']} × {item['quantity']} = {subtotal:.0f} ₽"
        )
    lines.append(f"\n<b>Итого: {total_price(items):.0f} ₽</b>")
    lines.append(f"<b>Позиций: {total_quantity(items)} шт.</b>")
    return "\n".join(lines)


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS
