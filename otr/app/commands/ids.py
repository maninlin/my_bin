def normalize_system_id(raw: str) -> str | None:
    """接受 15 或 00000015，补零到 8 位；非法返回 None。"""
    text = (raw or "").strip()
    if not text or not text.isdigit() or len(text) > 8:
        return None
    return text.zfill(8)


def parse_bool(raw: str) -> bool | None:
    text = (raw or "").strip().lower()
    if text in ("true", "1", "yes", "y"):
        return True
    if text in ("false", "0", "no", "n"):
        return False
    return None


def empty_or_text(raw: str) -> str | None:
    """单独 _ 表示清空；其它原样（去首尾空白）。"""
    text = (raw or "").strip()
    if text == "_":
        return None
    return text
