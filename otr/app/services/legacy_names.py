"""Map old 林/lin backup and database values onto the current 我/me names."""

from __future__ import annotations

LEGACY_FIELD_NAMES = {
    "is_lin_photo": "is_me_photo",
}

LEGACY_VALUE_MAP = {
    "owner": {
        "lin": "me",
        "Lin": "me",
        "LIN": "me",
        "林": "me",
    },
    "handling_method": {
        "lin_list": "me_list",
        "Lin_list": "me_list",
    },
    "is_listed": {
        "no_need_lin": "no_need_me",
    },
    "is_sold": {
        "no_need_lin": "no_need_me",
    },
    "is_deal_closed": {
        "no_need_lin": "no_need_me",
    },
}

LEGACY_BACKUP_LABELS = {
    "林": "我",
    "lin": "我",
    "Lin": "我",
}

LEGACY_LOG_USERS = frozenset({"我", "me", "林", "lin", "Lin"})


def normalize_backup_label(label: str | None) -> str:
    text = str(label or "").strip()
    return LEGACY_BACKUP_LABELS.get(text, text)


def is_legacy_log_user(username: str | None) -> bool:
    return str(username or "").strip() in LEGACY_LOG_USERS


def normalize_import_row(row: dict | None) -> dict:
    """Return a copy of a backup item row using current field names and values."""
    if not isinstance(row, dict):
        return {}
    mapped = dict(row)
    for old_name, new_name in LEGACY_FIELD_NAMES.items():
        if old_name in mapped and new_name not in mapped:
            mapped[new_name] = mapped[old_name]
    for field, value_map in LEGACY_VALUE_MAP.items():
        raw = mapped.get(field)
        if raw in value_map:
            mapped[field] = value_map[raw]
        elif isinstance(raw, str) and raw.strip() in value_map:
            mapped[field] = value_map[raw.strip()]
    return mapped
