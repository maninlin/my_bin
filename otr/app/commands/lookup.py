"""只读查找：/check /search /count /backup list /todo list。"""

from __future__ import annotations

import re

from app.commands.formatters import format_id_list, format_item_full, format_items_full
from app.commands.ids import normalize_system_id
from app.commands.result import CommandResult
from app.models import TODO_OWNER_OPTIONS, Item, Todo
from app.services.user_backup import list_online_backups

DEFAULT_LIMIT = 50

# 模型常把「以 f 开头」拆成多个词；这些不参与匹配
_SEARCH_STOPWORDS = frozenset(
    {
        "以",
        "的",
        "开头",
        "開頭",
        "结尾",
        "結尾",
        "结尾的",
        "用户",
        "编号",
        "用户编号",
        "商品",
        "全部",
        "所有",
        "包含",
        "含",
        "匹配",
        "搜索",
        "查找",
        "找",
    }
)


def _active_query():
    return Item.query.filter_by(is_deleted=False)


def _get_by_system_id(raw: str) -> Item | None:
    sid = normalize_system_id(raw)
    if not sid:
        return None
    return _active_query().filter_by(system_id=sid).first()


def cmd_check(kind: str, value: str) -> CommandResult:
    if kind == "sys":
        item = _get_by_system_id(value)
        if not item:
            return CommandResult(False, f"找不到系统编号 {value}", readonly=True)
        return CommandResult(True, format_item_full(item), readonly=True)

    # user：精确匹配用户编号，可多条
    code = (value or "").strip()
    if not code:
        return CommandResult(False, "请提供用户编号", readonly=True)
    items = (
        _active_query()
        .filter(Item.user_code == code)
        .order_by(Item.system_id.asc())
        .all()
    )
    if items:
        header = f"count={len(items)}"
        body = format_items_full(items)
        return CommandResult(True, f"{header}\n{body}", readonly=True)

    # 精确没有时：提示前缀搜索（避免模型误判「不存在」）
    prefix_hits = _match_items("user_num", [f"^{code}"], limit=DEFAULT_LIMIT)
    if prefix_hits:
        ids = " ".join(it.system_id for it in prefix_hits)
        return CommandResult(
            False,
            (
                f"找不到精确用户编号 {code}。"
                f"但有 {len(prefix_hits)} 条用户编号以「{code}」开头"
                f"（系统编号：{ids}）。"
                f"请改用：/search user_num ^{code}  或  /search user_num {code}*"
            ),
            readonly=True,
        )
    return CommandResult(
        False,
        (
            f"找不到用户编号 {code}。"
            f"若要找「以 {code} 开头」请用：/search user_num ^{code}"
        ),
        readonly=True,
    )


def cmd_show(raw_ids: list[str]) -> CommandResult:
    """按系统编号在前端指令页展示商品卡片；工具调用返回命中编号。"""
    if not raw_ids:
        return CommandResult(False, "请提供系统编号", readonly=True)

    found: list[str] = []
    missing: list[str] = []
    invalid: list[str] = []
    seen: set[str] = set()

    for raw in raw_ids:
        sid = normalize_system_id(raw)
        if not sid:
            invalid.append(raw)
            continue
        if sid in seen:
            continue
        seen.add(sid)
        item = _active_query().filter_by(system_id=sid).first()
        if item:
            found.append(sid)
        else:
            missing.append(sid)

    if not found:
        parts = ["比较没什么了"]
        if invalid:
            parts.append(f"无效编号: {' '.join(invalid)}")
        if missing:
            parts.append(f"未找到: {' '.join(missing)}")
        return CommandResult(False, "；".join(parts), readonly=True)

    lines = [f"count={len(found)}", f"show={' '.join(found)}"] + found
    if missing:
        lines.append(f"missing={' '.join(missing)}")
    if invalid:
        lines.append(f"invalid={' '.join(invalid)}")
    return CommandResult(True, "\n".join(lines), readonly=True, show_ids=found)


def _prepare_match_keys(keywords: list[str]) -> tuple[str, list[str]]:
    """
    解析关键词 → (mode, needles)。
    mode: contains | prefix | suffix
    支持：
      ^f / f* / prefix:f / 以f开头 / 拆开的「以 f 开头」
    """
    raw = [(k or "").strip() for k in keywords if (k or "").strip()]
    if not raw:
        return "contains", []

    # 单 token 短语
    if len(raw) == 1:
        k = raw[0]
        m = re.fullmatch(r"以(.+)开头", k)
        if m and m.group(1).strip():
            return "prefix", [m.group(1).strip().lower()]
        m = re.fullmatch(r"以(.+)结尾", k)
        if m and m.group(1).strip():
            return "suffix", [m.group(1).strip().lower()]
        m = re.fullmatch(r"(.+)开头", k)
        if m and m.group(1).strip() and m.group(1).strip() not in _SEARCH_STOPWORDS:
            return "prefix", [m.group(1).strip().lower()]
        m = re.fullmatch(r"(.+)结尾", k)
        if m and m.group(1).strip() and m.group(1).strip() not in _SEARCH_STOPWORDS:
            return "suffix", [m.group(1).strip().lower()]

    mode = "contains"
    if any(k in ("开头", "開頭") for k in raw) or any("开头" in k or "開頭" in k for k in raw):
        mode = "prefix"
    if any(k in ("结尾", "結尾") for k in raw) or any("结尾" in k or "結尾" in k for k in raw):
        mode = "suffix"

    needles: list[str] = []
    for k in raw:
        if k in _SEARCH_STOPWORDS:
            continue
        low = k.lower()
        if low.startswith("prefix:"):
            mode = "prefix"
            needle = k.split(":", 1)[1].strip()
            if needle:
                needles.append(needle.lower())
            continue
        if low.startswith("suffix:"):
            mode = "suffix"
            needle = k.split(":", 1)[1].strip()
            if needle:
                needles.append(needle.lower())
            continue
        if k.startswith("^") and len(k) > 1:
            mode = "prefix"
            needles.append(k[1:].lower())
            continue
        if k.endswith("*") and not k.startswith("*") and len(k) > 1:
            mode = "prefix"
            needles.append(k[:-1].lower())
            continue
        if k.startswith("*") and not k.endswith("*") and len(k) > 1:
            mode = "suffix"
            needles.append(k[1:].lower())
            continue
        # 去掉夹在中文里的「以X开头」残余
        m = re.fullmatch(r"以(.+)开头", k)
        if m and m.group(1).strip():
            mode = "prefix"
            needles.append(m.group(1).strip().lower())
            continue
        needles.append(k.lower())

    needles = [n for n in needles if n and n not in _SEARCH_STOPWORDS]
    return mode, needles


def _hay_matches(hay: str, mode: str, needles: list[str]) -> bool:
    if not needles:
        return False
    text = hay or ""
    if mode == "prefix":
        return all(text.startswith(n) for n in needles)
    if mode == "suffix":
        return all(text.endswith(n) for n in needles)
    return all(n in text for n in needles)


def _item_haystack(item: Item, stype: str) -> str:
    if stype == "item_name":
        return (item.name or "").lower()
    if stype == "user_num":
        return (item.user_code or "").lower()
    if stype == "status":
        return (item.overall_status or "").lower()
    # any
    return f"{item.user_code or ''} {item.name or ''} {item.overall_status}".lower()


def _match_items(stype: str, keywords: list[str], *, limit: int = DEFAULT_LIMIT) -> list[Item]:
    if stype == "id":
        raw = (keywords[0] if keywords else "") or ""
        raw = raw.strip()
        if not raw:
            return []
        if raw.isdigit() and len(raw) == 8:
            item = _active_query().filter_by(system_id=raw).first()
            return [item] if item else []
        needle = raw.lower().lstrip("^").rstrip("*")
        items = []
        for item in _active_query().order_by(Item.system_id.asc()).all():
            if needle in item.system_id.lower():
                items.append(item)
                if len(items) >= limit:
                    break
        return items

    mode, needles = _prepare_match_keys(keywords)
    if not needles:
        return []

    matched = []
    for item in _active_query().order_by(Item.system_id.asc()).all():
        hay = _item_haystack(item, stype)
        if _hay_matches(hay, mode, needles):
            matched.append(item)
            if len(matched) >= limit:
                break
    return matched


def cmd_search(stype: str, keywords: list[str], *, full: bool = False, limit: int = DEFAULT_LIMIT) -> CommandResult:
    mode, needles = _prepare_match_keys(keywords) if stype != "id" else ("contains", keywords)
    all_items = _match_items(stype, keywords, limit=10**9)
    truncated = len(all_items) > limit
    items = all_items[:limit]
    extra = ""
    if truncated:
        extra = f"\ntruncated=1 total={len(all_items)} 请缩小范围"
    if full:
        if not items:
            hint = ""
            if stype != "id" and needles:
                hint = f" mode={mode} keys={' '.join(needles)}"
            return CommandResult(True, f"count=0{hint}", readonly=True)
        return CommandResult(
            True,
            f"count={len(all_items)}\n{format_items_full(items)}{extra}",
            readonly=True,
        )
    # 默认列表：附带 mode 便于排错（count=0 时）
    text = format_id_list(items, count=len(all_items) if truncated else None)
    if truncated:
        text = f"{text}{extra}"
    if not items and stype != "id" and needles:
        text = f"{text}\nmode={mode} keys={' '.join(needles)}"
    return CommandResult(True, text, readonly=True)


def cmd_count(stype: str, keywords: list[str]) -> CommandResult:
    mode, needles = _prepare_match_keys(keywords) if stype != "id" else ("contains", [k.lower() for k in keywords if k.strip()])
    if stype != "id" and not needles:
        return CommandResult(False, "请提供关键词", readonly=True)
    if stype == "id" and not keywords:
        return CommandResult(False, "请提供关键词", readonly=True)

    items = _match_items(stype, keywords, limit=10**9)
    return CommandResult(True, f"count={len(items)}", readonly=True)


def cmd_backup_list() -> CommandResult:
    entries = list_online_backups()
    if not entries:
        return CommandResult(True, "count=0", readonly=True)
    lines = [f"count={len(entries)}"]
    for e in entries:
        tag = "自动" if e.get("is_auto") else e.get("backup_by") or "未知"
        lines.append(f"{e['filename']}\t{tag}\t{e.get('display_at') or ''}")
    return CommandResult(True, "\n".join(lines), readonly=True)


def cmd_todo_list(scope: str = "open") -> CommandResult:
    """列出待办。scope: open|done|all。"""
    q = Todo.query
    if scope == "open":
        q = q.filter_by(is_done=False)
    elif scope == "done":
        q = q.filter_by(is_done=True)
    todos = q.order_by(Todo.is_done.asc(), Todo.created_at.desc(), Todo.id.desc()).all()
    if not todos:
        return CommandResult(True, f"count=0 scope={scope}", readonly=True)
    lines = [f"count={len(todos)} scope={scope}"]
    for t in todos:
        owner = TODO_OWNER_OPTIONS.get(t.owner, t.owner)
        status = "done" if t.is_done else "open"
        lines.append(f"{t.id}\t{status}\t{owner}\t{t.content}")
    return CommandResult(True, "\n".join(lines), readonly=True)
