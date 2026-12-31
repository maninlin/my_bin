import json
from datetime import datetime
from pathlib import Path

from flask import current_app, has_request_context, request


def _log_dir() -> Path:
    return Path(current_app.config["LOG_DIR"])


def ensure_logs_dir() -> Path:
    path = _log_dir()
    path.mkdir(parents=True, exist_ok=True)
    return path


def append_operation_log(operator: str, operation: str, when: datetime | None = None) -> None:
    text = (operation or "").strip()
    if not text:
        return
    try:
        log_dir = ensure_logs_dir()
        moment = when or datetime.now()
        path = log_dir / f"{moment.strftime('%Y-%m-%d')}.log"
        entry = {
            "operator": (operator or "未知").strip() or "未知",
            "operation": text,
            "time": moment.strftime("%Y-%m-%d %H:%M:%S"),
        }
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:
        pass


def log_current_operation(operation: str) -> None:
    operator = "未知"
    if has_request_context():
        from app.services.auth import get_logged_in_user

        account = get_logged_in_user(request)
        if account:
            operator = str(account.get("user", "未知"))
    append_operation_log(operator, operation)


def list_log_dates() -> list[str]:
    log_dir = ensure_logs_dir()
    dates = [path.stem for path in log_dir.glob("*.log") if path.is_file()]
    return sorted(dates, reverse=True)


def _parse_log_line(line: str) -> dict | None:
    text = (line or "").strip()
    if not text:
        return None
    try:
        row = json.loads(text)
    except Exception:
        return None
    if not isinstance(row, dict):
        return None
    return {
        "operator": str(row.get("operator", "未知")),
        "operation": str(row.get("operation", "")),
        "time": str(row.get("time", "")),
    }


def read_log_entries(date: str | None = None) -> list[dict]:
    log_dir = ensure_logs_dir()
    entries: list[dict] = []
    if date:
        path = log_dir / f"{date}.log"
        if not path.is_file():
            return []
        sources = [path]
    else:
        sources = sorted(log_dir.glob("*.log"), reverse=True)

    for path in sources:
        try:
            for line in path.read_text(encoding="utf-8").splitlines():
                row = _parse_log_line(line)
                if row:
                    entries.append(row)
        except Exception:
            continue

    entries.sort(key=lambda e: e.get("time", ""), reverse=True)
    return entries


def list_operators(entries: list[dict]) -> list[str]:
    names = sorted({e.get("operator", "未知") for e in entries if e.get("operator")})
    return names


def filter_log_entries(
    entries: list[dict],
    operator: str | None = None,
    keyword: str | None = None,
) -> list[dict]:
    op = (operator or "").strip()
    q = (keyword or "").strip().lower()
    result = entries
    if op:
        result = [e for e in result if e.get("operator") == op]
    if q:
        result = [
            e
            for e in result
            if q in e.get("operation", "").lower()
            or q in e.get("operator", "").lower()
            or q in e.get("time", "").lower()
        ]
    return result
