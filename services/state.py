_user_state: dict[int, dict] = {}


def set_state(user_id: int, step: str, **data) -> None:
    prev = _user_state.get(user_id, {})
    flow_msg_id = data.pop("flow_msg_id", prev.get("flow_msg_id"))
    _user_state[user_id] = {"step": step, **data}
    if flow_msg_id is not None:
        _user_state[user_id]["flow_msg_id"] = flow_msg_id


def clear_state(user_id: int) -> None:
    _user_state.pop(user_id, None)


def get_state(user_id: int) -> dict:
    return _user_state.get(user_id, {})


def get_step(user_id: int) -> str | None:
    return get_state(user_id).get("step")


def set_flow_message(user_id: int, message_id: int) -> None:
    if user_id not in _user_state:
        _user_state[user_id] = {}
    _user_state[user_id]["flow_msg_id"] = message_id


def pop_flow_message(user_id: int) -> int | None:
    return _user_state.get(user_id, {}).pop("flow_msg_id", None)


def set_hint_message(user_id: int, message_id: int) -> None:
    if user_id not in _user_state:
        _user_state[user_id] = {}
    _user_state[user_id]["hint_msg_id"] = message_id


def pop_hint_message(user_id: int) -> int | None:
    return _user_state.get(user_id, {}).pop("hint_msg_id", None)
