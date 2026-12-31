"""快捷观察页：行内「下一步」撤回（session 存快照）。"""

from __future__ import annotations

from datetime import datetime, timedelta

from flask import session

from app.services.undo_manager import UNDO_WINDOW_SECONDS, delete_backup_file

OBSERVE_UNDO_SESSION_KEY = "observe_row_undo"


def _now_utc() -> datetime:
    return datetime.utcnow()


def _store() -> dict:
    raw = session.get(OBSERVE_UNDO_SESSION_KEY)
    return raw if isinstance(raw, dict) else {}


def _save_store(store: dict) -> None:
    session[OBSERVE_UNDO_SESSION_KEY] = store
    session.modified = True


def _entry_valid(entry: dict, now: datetime | None = None) -> bool:
    if not isinstance(entry, dict):
        return False
    at_raw = entry.get("at", "")
    if not isinstance(at_raw, str) or not at_raw:
        return False
    try:
        at = datetime.fromisoformat(at_raw)
    except Exception:
        return False
    now = now or _now_utc()
    return now - at <= timedelta(seconds=UNDO_WINDOW_SECONDS)


def cleanup_expired_observe_undo(now: datetime | None = None) -> None:
    now = now or _now_utc()
    store = _store()
    changed = False
    for sid in list(store.keys()):
        entry = store.get(sid)
        if not _entry_valid(entry, now):
            backup = entry.get("backup_file") if isinstance(entry, dict) else None
            if isinstance(backup, str) and backup:
                delete_backup_file(backup)
            store.pop(sid, None)
            changed = True
    if changed:
        _save_store(store)


def store_observe_next_undo(system_id: str, snapshot: dict, backup_file: str | None) -> None:
    cleanup_expired_observe_undo()
    store = _store()
    store[system_id] = {
        "snapshot": snapshot,
        "backup_file": backup_file or "",
        "at": _now_utc().isoformat(),
    }
    _save_store(store)


def pop_observe_next_undo(system_id: str) -> dict | None:
    cleanup_expired_observe_undo()
    store = _store()
    entry = store.pop(system_id, None)
    _save_store(store)
    if not entry or not _entry_valid(entry):
        if isinstance(entry, dict):
            backup = entry.get("backup_file")
            if isinstance(backup, str) and backup:
                delete_backup_file(backup)
        return None
    return entry


def can_undo_observe_next(system_id: str) -> bool:
    cleanup_expired_observe_undo()
    entry = _store().get(system_id)
    return _entry_valid(entry)


def list_observe_undo_system_ids() -> list[str]:
    cleanup_expired_observe_undo()
    return list(_store().keys())
