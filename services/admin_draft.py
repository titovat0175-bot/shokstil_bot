def empty_draft() -> dict:
    return {
        "category": "",
        "name": "",
        "description": "",
        "price": None,
        "variants": [],
    }


def draft_summary(draft: dict) -> str:
    from config import CATEGORIES

    cat = CATEGORIES.get(draft.get("category"), draft.get("category", "—"))
    lines = [
        "📋 <b>Черновик товара</b>",
        "",
        f"Категория: {cat}",
        f"Название: {draft.get('name') or '—'}",
        f"Описание: {draft.get('description') or '—'}",
        f"Цена: {draft['price']:.0f} ₽" if draft.get("price") is not None else "Цена: —",
    ]
    variants = draft.get("variants") or []
    if variants:
        lines.append("")
        lines.append(f"<b>Варианты ({len(variants)}):</b>")
        for size, color, qty in variants[:15]:
            lines.append(f"• {size} / {color} — {qty} шт.")
        if len(variants) > 15:
            lines.append(f"... и ещё {len(variants) - 15}")
    return "\n".join(lines)


def variants_preview(variants: list) -> str:
    if not variants:
        return "Варианты не добавлены."
    lines = [f"<b>{len(variants)} позиций:</b>"]
    for size, color, qty in variants[:20]:
        lines.append(f"• {size} / {color} — {qty} шт.")
    if len(variants) > 20:
        lines.append(f"... и ещё {len(variants) - 20}")
    return "\n".join(lines)
