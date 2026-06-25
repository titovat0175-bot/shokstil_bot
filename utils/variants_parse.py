def expand_sizes(size_part: str) -> list[str]:
    size_part = size_part.strip()
    if ";" in size_part:
        return [s.strip() for s in size_part.split(";") if s.strip()]
    if "-" in size_part:
        parts = size_part.split("-", 1)
        if len(parts) == 2 and parts[0].strip().isdigit() and parts[1].strip().isdigit():
            start, end = int(parts[0]), int(parts[1])
            if start <= end:
                return [str(n) for n in range(start, end + 1)]
    return [size_part]


def parse_variant_lines(text: str) -> tuple[list[tuple[str, str, int]], list[str]]:
    """
    Парсит строки: размер, цвет, количество
    Примеры:
      38, чёрный, 5
      38-40, белый, 3
      38;39;40, бежевый, 2
    """
    variants: list[tuple[str, str, int]] = []
    errors: list[str] = []
    for i, raw_line in enumerate(text.strip().splitlines(), 1):
        line = raw_line.strip()
        if not line:
            continue
        parts = [p.strip() for p in line.replace("|", ",").split(",") if p.strip()]
        if len(parts) < 3:
            errors.append(f"Строка {i}: формат «размер, цвет, количество»")
            continue
        size_part, color, qty_str = parts[0], parts[1], parts[2]
        try:
            qty = int(qty_str)
            if qty < 0:
                raise ValueError
        except ValueError:
            errors.append(f"Строка {i}: некорректное количество «{qty_str}»")
            continue
        sizes = expand_sizes(size_part)
        for size in sizes:
            variants.append((size, color, qty))
    return variants, errors
