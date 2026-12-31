import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from flask import current_app

from app.models import IdCounter, Item
from app.services.legacy_names import normalize_backup_label

# 人为线上备份（我/靳/恢复前）不因数量自动删除
MANUAL_BACKUP_LABELS = frozenset({"靳", "我", "林", "恢复前"})
AUTO_BACKUP_LABEL = "自动"
MAX_AUTO_BACKUPS = 10
AUTO_BACKUP_INTERVAL = timedelta(hours=6)


def _user_backup_dir() -> Path:
    return Path(current_app.config["USER_BACKUP_DIR"])


def ensure_user_backup_dir() -> Path:
    path = _user_backup_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _serialize_item(item: Item) -> dict:
    row = {}
    for col in Item.__table__.columns:
        val = getattr(item, col.name)
        if isinstance(val, (datetime, date)):
            row[col.name] = val.isoformat()
        elif isinstance(val, Decimal):
            row[col.name] = str(val)
        else:
            row[col.name] = val
    return row


def build_backup_payload(backup_by: str | None = None, backup_type: str | None = None) -> dict:
    items = Item.query.order_by(Item.system_id.asc()).all()
    counter = IdCounter.query.first()
    now = datetime.now()
    if backup_type is None:
        if backup_by == AUTO_BACKUP_LABEL:
            backup_type = "auto"
        elif backup_by:
            backup_type = "online"
        else:
            backup_type = "export"
    payload = {
        "version": 2,
        "data_version": "onway-0",
        "backup_type": backup_type,
        "generated_at": now.isoformat(),
        "next_id": counter.next_id if counter else 1,
        "items": [_serialize_item(item) for item in items],
    }
    if backup_by:
        payload["backup_by"] = backup_by
        payload["backup_at"] = now.isoformat()
    return payload


def _backup_sort_key(path: Path) -> datetime:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        raw = payload.get("backup_at") or payload.get("generated_at")
        if raw:
            return datetime.fromisoformat(str(raw))
    except Exception:
        pass
    return datetime.fromtimestamp(path.stat().st_mtime)


def _read_backup_meta(path: Path) -> dict:
    backup_by = "未知"
    backup_type = None
    backup_at = None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        backup_by = normalize_backup_label(payload.get("backup_by") or "未知")
        backup_type = payload.get("backup_type")
        backup_at = payload.get("backup_at") or payload.get("generated_at")
    except Exception:
        pass
    if not backup_at:
        backup_at = datetime.fromtimestamp(path.stat().st_mtime).isoformat()
    return {
        "backup_by": backup_by,
        "backup_type": backup_type,
        "backup_at": backup_at,
    }


def _is_auto_backup(path: Path, meta: dict | None = None) -> bool:
    info = meta or _read_backup_meta(path)
    if info.get("backup_type") == "auto":
        return True
    if info.get("backup_by") == AUTO_BACKUP_LABEL:
        return True
    # 文件名兼容：userbackup_..._自动.txt / ..._自动_2.txt
    if AUTO_BACKUP_LABEL in path.stem.split("_"):
        return True
    return False


def _list_auto_backup_files() -> list[Path]:
    files = []
    for path in ensure_user_backup_dir().glob("userbackup_*.txt"):
        if _is_auto_backup(path):
            files.append(path)
    files.sort(key=_backup_sort_key)
    return files


def _prune_auto_backups() -> None:
    """只清理「自动」备份，最多保留 MAX_AUTO_BACKUPS 个；人为备份永不因此删除。"""
    files = _list_auto_backup_files()
    while len(files) > MAX_AUTO_BACKUPS:
        oldest = files.pop(0)
        try:
            oldest.unlink()
        except Exception:
            pass


def _unique_backup_path(label: str) -> Path:
    """生成不覆盖的备份路径（同秒多次时追加序号）。"""
    root = ensure_user_backup_dir()
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = f"userbackup_{stamp}_{label}"
    path = root / f"{base}.txt"
    if not path.exists():
        return path
    idx = 2
    while True:
        path = root / f"{base}_{idx}.txt"
        if not path.exists():
            return path
        idx += 1


def save_online_backup(backup_by_label: str) -> Path:
    """人为线上备份：我 / 靳 / 恢复前。不会触发自动备份数量清理。"""
    ensure_user_backup_dir()
    allowed = ("靳", "我", "恢复前")
    safe_label = backup_by_label if backup_by_label in allowed else "未知"
    path = _unique_backup_path(safe_label)
    payload = build_backup_payload(backup_by=safe_label, backup_type="online")
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def save_auto_backup() -> Path:
    """自动备份：与人为备份同目录，标记为「自动」。"""
    ensure_user_backup_dir()
    path = _unique_backup_path(AUTO_BACKUP_LABEL)
    payload = build_backup_payload(backup_by=AUTO_BACKUP_LABEL, backup_type="auto")
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    _prune_auto_backups()
    return path


def _last_auto_backup_time() -> datetime | None:
    files = _list_auto_backup_files()
    if not files:
        return None
    return _backup_sort_key(files[-1])


def maybe_auto_backup() -> Path | None:
    """
    在用户操作时调用：若距上次自动备份已超过 6 小时，则新建一次自动备份，
    并删除超出的旧自动备份（最多保留 10 个）。人为备份不受影响。
    """
    try:
        last = _last_auto_backup_time()
        now = datetime.now()
        if last is not None:
            # backup_at 可能是 utcnaive；统一按 naive 本地/文件时间比较
            try:
                if last.tzinfo is not None:
                    last = last.replace(tzinfo=None)
            except Exception:
                pass
            if now - last < AUTO_BACKUP_INTERVAL:
                return None
        return save_auto_backup()
    except Exception:
        return None


def get_online_backup_path(filename: str) -> Path | None:
    safe_name = Path(filename).name
    if safe_name != filename or not safe_name.startswith("userbackup_") or not safe_name.endswith(".txt"):
        return None
    path = ensure_user_backup_dir() / safe_name
    if not path.is_file():
        return None
    return path


def restore_online_backup(filename: str) -> tuple[bool, str]:
    from app.i18n import t
    from app.services.undo_manager import restore_from_backup

    path = get_online_backup_path(filename)
    if not path:
        return False, t("backup.not_found")
    save_online_backup("恢复前")
    result = restore_from_backup(path)
    if result.ok:
        return True, t("backup.restored", name=path.name)
    return False, result.message


def list_online_backups() -> list[dict]:
    ensure_user_backup_dir()
    entries = []
    for path in ensure_user_backup_dir().glob("userbackup_*.txt"):
        meta = _read_backup_meta(path)
        backup_at = meta["backup_at"]
        try:
            dt = datetime.fromisoformat(str(backup_at))
            display_at = dt.strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            display_at = str(backup_at)
        entries.append(
            {
                "filename": path.name,
                "backup_by": meta["backup_by"],
                "backup_at": backup_at,
                "display_at": display_at,
                "is_auto": _is_auto_backup(path, meta),
            }
        )
    entries.sort(key=lambda e: e["backup_at"] or "", reverse=True)
    return entries
