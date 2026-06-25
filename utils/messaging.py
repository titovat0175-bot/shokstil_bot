from keyboards import main_menu
from services import cart, state
import db


def safe_delete(bot, chat_id: int, message_id: int) -> None:
    try:
        bot.delete_message(chat_id, message_id)
    except Exception:
        pass


def delete_flow_screen(bot, chat_id: int, user_id: int) -> None:
    msg_id = state.pop_flow_message(user_id)
    if msg_id:
        safe_delete(bot, chat_id, msg_id)


def track_message(user_id: int | None, message) -> None:
    if user_id and message:
        state.set_flow_message(user_id, message.message_id)


def send_text(bot, chat_id: int, text: str, reply_markup=None):
    return bot.send_message(chat_id, text, reply_markup=reply_markup)


def send_step(
    bot,
    chat_id: int,
    user_id: int,
    text: str,
    reply_markup=None,
    user_message_id: int | None = None,
):
    delete_flow_screen(bot, chat_id, user_id)
    if user_message_id:
        safe_delete(bot, chat_id, user_message_id)
    msg = bot.send_message(chat_id, text, reply_markup=reply_markup)
    track_message(user_id, msg)
    return msg


def finish_step(
    bot,
    chat_id: int,
    user_id: int,
    text: str,
    reply_markup=None,
    user_message_id: int | None = None,
    clear_user_state: bool = True,
):
    delete_flow_screen(bot, chat_id, user_id)
    if user_message_id:
        safe_delete(bot, chat_id, user_message_id)
    if clear_user_state:
        state.clear_state(user_id)
    return bot.send_message(chat_id, text, reply_markup=reply_markup)


def edit_text(
    bot,
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup=None,
    user_id: int | None = None,
) -> bool:
    try:
        bot.edit_message_text(text, chat_id, message_id, reply_markup=reply_markup)
        if user_id:
            state.set_flow_message(user_id, message_id)
        return True
    except Exception:
        return False


def replace_with_text(
    bot,
    chat_id: int,
    message_id: int,
    text: str,
    reply_markup=None,
    user_id: int | None = None,
):
    safe_delete(bot, chat_id, message_id)
    msg = send_text(bot, chat_id, text, reply_markup=reply_markup)
    track_message(user_id, msg)
    return msg


def replace_with_photo(
    bot,
    chat_id: int,
    message_id: int,
    photo_id: str,
    caption: str,
    reply_markup=None,
    user_id: int | None = None,
):
    safe_delete(bot, chat_id, message_id)
    msg = bot.send_photo(chat_id, photo_id, caption=caption, reply_markup=reply_markup)
    track_message(user_id, msg)
    return msg


def show_product(
    bot,
    chat_id: int,
    message_id: int,
    product,
    text: str,
    reply_markup,
    photo_id: str | None = None,
    user_id: int | None = None,
):
    if photo_id is None:
        photo_id = db.resolve_product_photo(product["id"])
    if photo_id:
        return replace_with_photo(
            bot, chat_id, message_id, photo_id, text, reply_markup, user_id=user_id
        )
    return replace_with_text(bot, chat_id, message_id, text, reply_markup, user_id=user_id)


def show_variant(
    bot,
    chat_id: int,
    message_id: int,
    product,
    variant,
    text: str,
    reply_markup,
    user_id: int | None = None,
):
    photo_id = db.resolve_variant_photo(variant, product)
    if photo_id:
        return replace_with_photo(
            bot, chat_id, message_id, photo_id, text, reply_markup, user_id=user_id
        )
    return replace_with_text(bot, chat_id, message_id, text, reply_markup, user_id=user_id)


def refresh_main_menu(bot, chat_id: int, user_id: int, is_admin: bool, text: str | None = None) -> None:
    prev = state.pop_hint_message(user_id)
    if prev:
        safe_delete(bot, chat_id, prev)
    count = cart.total_quantity(cart.get_items(user_id))
    pre_count = db.count_user_preorders(user_id)
    msg = bot.send_message(
        chat_id,
        text or (f"🧺 В корзине: <b>{count}</b> шт." if count else "🧺 Корзина пуста."),
        reply_markup=main_menu(is_admin, count, pre_count),
    )
    state.set_hint_message(user_id, msg.message_id)
