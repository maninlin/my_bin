import json
import os
import sqlite3
import threading
from dataclasses import dataclass
from datetime import datetime, timedelta, date
from decimal import Decimal
from pathlib import Path

from flask import current_app, has_request_context, request

from app import db
from app.models import IdCounter, Item
from app.services.legacy_names import LEGACY_FIELD_NAMES, normalize_import_row


MAX_UNDO_FILES = 10
UNDO_WINDOW_SECONDS = 600  # 10 分钟

# 字段类型解析（与导入备份保持一致）
DATE_FIELDS = {"purchased_at", "stocked_at", "sold_at", "shipped_at"}
DATETIME_FIELDS = {"deleted_at", "luxury_deleted_at", "created_at", "updated_at"}
NUMERIC_FIELDS = {"list_price", "floor_price"}


def _undo_backup_dir() -> Path:
    return Path(current_app.config["UNDO_BACKUP_DIR"])


def _last_operation_cache_file() -> Path:
    return Path(current_app.config["LAST_OPERATION_CACHE_FILE"])


@dataclass(frozen=True)
class UndoResult:
    ok: bool
    message: str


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


def _parse_import_value(field: str, value):
    if value in ("", None):
        return None
    if field in DATE_FIELDS:
        if isinstance(value, str):
            return date.fromisoformat(value[:10])
        return None
    if field in DATETIME_FIELDS:
        if isinstance(value, str):
            return datetime.fromisoformat(value)
        return None
    if field in NUMERIC_FIELDS:
        if isinstance(value, (int, float)):
            return int(value)
        if isinstance(value, str):
            text = value.strip()
            if not text:
                return None
            if text.isdigit():
                return int(text)
            try:
                return int(Decimal(text))
            except Exception:
                return None
        return None
    return value


def _ensure_undo_dir():
    _undo_backup_dir().mkdir(parents=True, exist_ok=True)


def set_last_operation_text(text: str):
    """写入上一次执行操作的简述（独立缓存文件）。"""
    try:
        cleaned = (text or "").strip()
        if not cleaned:
            return
        payload = {
            "text": cleaned,
            "updated_at": _now_utc().isoformat(),
        }
        _last_operation_cache_file().write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        from app.services.operation_log import log_current_operation

        log_current_operation(cleaned)
    except Exception:
        # 记录缓存失败不应阻塞主流程
        pass

    # 自动备份放到响应之后，避免挡住流程按钮
    _schedule_auto_backup()


def get_last_operation_text() -> str:
    """读取上一次执行操作的简述。"""
    try:
        cache = _last_operation_cache_file()
        if not cache.exists():
            return ""
        raw = cache.read_text(encoding="utf-8")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return ""
        text = payload.get("text", "")
        return text.strip() if isinstance(text, str) else ""
    except Exception:
        return ""


def get_last_operation_updated_at() -> str:
    """读取上一次执行操作的写入时间（ISO 字符串）。"""
    try:
        cache = _last_operation_cache_file()
        if not cache.exists():
            return ""
        raw = cache.read_text(encoding="utf-8")
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            return ""
        val = payload.get("updated_at", "")
        return val.strip() if isinstance(val, str) else ""
    except Exception:
        return ""


def _now_utc() -> datetime:
    return datetime.utcnow()


def _schedule_auto_backup() -> None:
    try:
        app = current_app._get_current_object()
    except Exception:
        return

    def _run():
        try:
            with app.app_context():
                from app.services.user_backup import maybe_auto_backup

                maybe_auto_backup()
        except Exception:
            pass

    threading.Thread(target=_run, daemon=True).start()


def _inventory_db_path() -> Path | None:
    uri = str(current_app.config.get("SQLALCHEMY_DATABASE_URI") or "")
    if not uri.startswith("sqlite:///"):
        return None
    raw = uri[len("sqlite:///"):]
    if not raw or raw == ":memory:":
        return None
    return Path(raw)


def _sqlite_backup_copy(src: Path, dst: Path) -> None:
    src_conn = sqlite3.connect(str(src))
    try:
        dst_conn = sqlite3.connect(str(dst))
        try:
            src_conn.backup(dst_conn)
        finally:
            dst_conn.close()
    finally:
        src_conn.close()


def _backup_filename(ts: datetime, idx: int, suffix: str = ".db") -> str:
    # 用可解析的时间戳作为文件名主键
    return f"undo_{ts.strftime('%Y%m%d_%H%M%S')}_{idx}{suffix}"


def _iter_backup_paths() -> list[Path]:
    undo_dir = _undo_backup_dir()
    if not undo_dir.exists():
        return []
    return list(undo_dir.glob("undo_*.txt")) + list(undo_dir.glob("undo_*.db"))


def _list_backup_files() -> list[Path]:
    return sorted(_iter_backup_paths(), key=lambda p: p.stat().st_mtime)


def _parse_backup_time(path: Path) -> datetime | None:
    # undo_YYYYmmdd_HHMMSS_idx.txt
    name = path.name
    try:
        ts_part = name.split("_", 2)[1]  # YYYYmmdd
        rest = name.split("_", 2)[2]     # HHMMSS_idx.txt  or HHMMSS_idx
        hhmmss_part = rest.split("_", 1)[0]
        return datetime.strptime(f"{ts_part}_{hhmmss_part}", "%Y%m%d_%H%M%S")
    except Exception:
        return None


def cleanup_expired_backups(now: datetime | None = None) -> int:
    """
    删除超过 10 分钟的备份文件。
    """
    _ensure_undo_dir()
    now = now or _now_utc()
    cutoff = now - timedelta(seconds=UNDO_WINDOW_SECONDS)
    removed = 0
    for f in _iter_backup_paths():
        ts = _parse_backup_time(f) or datetime.fromtimestamp(f.stat().st_mtime)
        if ts < cutoff:
            try:
                f.unlink()
                removed += 1
            except Exception:
                pass
    return removed


def create_undo_backup() -> Path | None:
    """
    保存一次“可撤回”的快照（操作前状态）。
    返回本次生成的备份文件路径（或 None）。
    """
    # 撤回本身不应产生新的可撤回备份
    if has_request_context() and request.endpoint in (
        "items.undo_last_operation",
        "observe.observe_undo_next",
    ):
        return None

    _ensure_undo_dir()
    now = _now_utc()

    # idx 防止同一秒多次生成时覆盖
    existing = _iter_backup_paths()
    idx = len(existing) + 1
    out_path = None

    db_path = _inventory_db_path()
    if db_path and db_path.is_file():
        filename = _backup_filename(now, idx, ".db")
        candidate = _undo_backup_dir() / filename
        try:
            _sqlite_backup_copy(db_path, candidate)
            out_path = candidate
        except Exception:
            try:
                if candidate.exists():
                    candidate.unlink()
            except Exception:
                pass

    if out_path is None:
        items = Item.query.order_by(Item.system_id.asc()).all()
        counter = IdCounter.query.first()
        payload = {
            "version": 1,
            "generated_at": now.isoformat(),
            "next_id": counter.next_id if counter else 1,
            "items": [_serialize_item(i) for i in items],
        }
        filename = _backup_filename(now, idx, ".txt")
        out_path = _undo_backup_dir() / filename
        content = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        out_path.write_text(content, encoding="utf-8")

    # 保留最多 10 个
    all_files = _list_backup_files()
    if len(all_files) > MAX_UNDO_FILES:
        for f in all_files[: len(all_files) - MAX_UNDO_FILES]:
            try:
                f.unlink()
            except Exception:
                pass

    return out_path


def _restore_from_sqlite_backup(path: Path) -> UndoResult:
    """从库快照恢复 items 与 id_counter，范围与旧 JSON 撤回一致。"""
    from app.i18n import t

    dest = _inventory_db_path()
    if dest is None or not dest.is_file():
        return UndoResult(False, t("undo.fail_db"))

    db.session.remove()
    conn = None
    try:
        conn = sqlite3.connect(str(dest))
        conn.execute("ATTACH DATABASE ? AS undo", (str(path),))
        conn.execute("BEGIN")
        dest_cols = [row[1] for row in conn.execute("PRAGMA table_info(items)")]
        undo_cols = {row[1] for row in conn.execute("PRAGMA undo.table_info(items)")}
        select_exprs = []
        insert_cols = []
        for col in dest_cols:
            source = col
            if col not in undo_cols:
                legacy = next((old for old, new in LEGACY_FIELD_NAMES.items() if new == col), None)
                if legacy and legacy in undo_cols:
                    source = legacy
                else:
                    continue
            insert_cols.append(col)
            select_exprs.append(source)
        if not insert_cols:
            raise RuntimeError("undo backup has no compatible item columns")
        conn.execute("DELETE FROM items")
        conn.execute(
            "INSERT INTO items ({cols}) SELECT {exprs} FROM undo.items".format(
                cols=", ".join(insert_cols),
                exprs=", ".join(select_exprs),
            )
        )
        conn.execute("DELETE FROM id_counter")
        conn.execute("INSERT INTO id_counter SELECT * FROM undo.id_counter")
        dest_item_cols = {row[1] for row in conn.execute("PRAGMA table_info(items)")}
        if "owner" in dest_item_cols:
            conn.execute("UPDATE items SET owner = 'me' WHERE owner IN ('lin', '林')")
        if "handling_method" in dest_item_cols:
            conn.execute(
                "UPDATE items SET handling_method = 'me_list' WHERE handling_method = 'lin_list'"
            )
        for field in ("is_listed", "is_sold", "is_deal_closed"):
            if field in dest_item_cols:
                conn.execute(
                    f"UPDATE items SET {field} = 'no_need_me' WHERE {field} = 'no_need_lin'"
                )
        conn.execute("COMMIT")
        conn.execute("DETACH DATABASE undo")
    except Exception:
        if conn is not None:
            try:
                conn.execute("ROLLBACK")
            except Exception:
                pass
        return UndoResult(False, t("undo.fail_db"))
    finally:
        if conn is not None:
            conn.close()
        db.session.remove()

    return UndoResult(True, t("undo.ok"))


def restore_from_backup(path: Path) -> UndoResult:
    """
    使用备份库中的快照恢复数据库。
    """
    from app.i18n import t

    if not path.exists():
        return UndoResult(False, t("undo.fail_no_backup"))
    if path.suffix.lower() == ".db":
        return _restore_from_sqlite_backup(path)
    try:
        raw = path.read_text(encoding="utf-8")
        payload = json.loads(raw)
    except Exception:
        return UndoResult(False, t("undo.fail_corrupt"))

    rows = payload.get("items")
    if not isinstance(rows, list):
        return UndoResult(False, t("undo.fail_no_items"))

    next_id = payload.get("next_id", 1)

    try:
        # 清空再恢复（撤回只用于本地小项目）
        Item.query.delete(synchronize_session=False)

        for row in rows:
            if not isinstance(row, dict):
                continue
            system_id = row.get("system_id")
            if not system_id:
                continue
            item = Item(system_id=system_id)
            row = normalize_import_row(row)
            # 从备份写回所有可用字段
            for col in Item.__table__.columns:
                if col.name == "id":
                    continue
                if col.name == "system_id":
                    continue
                if col.name in row:
                    setattr(item, col.name, _parse_import_value(col.name, row[col.name]))
            from app.services.onway import apply_onway_from_import_row

            apply_onway_from_import_row(item, row)
            db.session.add(item)

        counter = IdCounter.query.first()
        if not counter:
            counter = IdCounter(next_id=int(next_id or 1))
            db.session.add(counter)
        else:
            counter.next_id = int(next_id or 1)

        db.session.commit()
    except Exception:
        db.session.rollback()
        from app.i18n import t

        return UndoResult(False, t("undo.fail_db"))

    from app.i18n import t

    return UndoResult(True, t("undo.ok"))


def undo_last_operation() -> UndoResult:
    """
    撤回最近一次操作：
    - 仅允许撤回最近一次备份对应的操作（备份时间距当前 < 10 分钟）
    - 超过 10 分钟则拒绝，并删除过期备份
    - 成功后删除该次使用的备份文件
    """
    _ensure_undo_dir()
    now = _now_utc()

    # 先清理过期备份（>10分钟）
    cleanup_expired_backups(now)

    from app.i18n import t

    files = _list_backup_files()
    if not files:
        return UndoResult(False, t("undo.none_or_expired"))

    # 最新的备份
    latest = files[-1]
    ts = _parse_backup_time(latest) or datetime.fromtimestamp(latest.stat().st_mtime)
    if now - ts > timedelta(seconds=UNDO_WINDOW_SECONDS):
        cleanup_expired_backups(now)
        return UndoResult(False, t("undo.too_old"))

    result = restore_from_backup(latest)
    if not result.ok:
        return result

    try:
        latest.unlink()
    except Exception:
        pass

    return UndoResult(True, result.message)


def item_snapshot(item: Item) -> dict:
    """单条商品字段快照（用于行级撤回）。"""
    return _serialize_item(item)


def restore_item_from_snapshot(item: Item, snapshot: dict) -> None:
    """用快照写回单条商品（不含 id / system_id）。"""
    for col in Item.__table__.columns:
        if col.name in ("id", "system_id"):
            continue
        if col.name in snapshot:
            setattr(item, col.name, _parse_import_value(col.name, snapshot[col.name]))


def delete_backup_file(filename: str) -> None:
    """删除指定 undo 备份文件（忽略失败）。"""
    if not filename:
        return
    path = _undo_backup_dir() / filename
    try:
        if path.exists():
            path.unlink()
    except Exception:
        pass


def can_undo_now(now: datetime | None = None) -> bool:
    """
    判断“当前是否可以撤回”：
    - 自动清理超过 10 分钟的备份
    - 若存在最近一次备份且距离当前 < 10 分钟，则可撤回
    """
    _ensure_undo_dir()
    now = now or _now_utc()
    cleanup_expired_backups(now)

    files = _list_backup_files()
    if not files:
        return False

    latest = files[-1]
    ts = _parse_backup_time(latest) or datetime.fromtimestamp(latest.stat().st_mtime)
    return now - ts <= timedelta(seconds=UNDO_WINDOW_SECONDS)

