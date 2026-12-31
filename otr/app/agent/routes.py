"""Agent 页面：自然语言 → 查库 → /show 展示卡片 → 写指令人工确认后由 Agent 执行。"""

import random

from flask import Blueprint, flash, render_template, request, session

from app.agent.runner import run_agent
from app.commands.confirm import consume_confirm_token, issue_confirm_token, normalize_command_text
from app.commands.describe import describe_parsed, high_risk_warnings, is_readonly_op
from app.commands.executor import AGENT_MAX_LINES, parse_command_lines, run_parsed_list
from app.commands.ids import normalize_system_id
from app.i18n import flash_t, t
from app.models import (
    DEAL_STATUS_DISPLAY,
    DEFAULT_OWNER,
    HANDLING_METHOD_OPTIONS,
    LISTED_STATUS_DISPLAY,
    OWNER_OPTIONS,
    REPAIR_STATUS_OPTIONS,
    SOLD_STATUS_DISPLAY,
    TRI_STATE_OPTIONS,
    Item,
)

agent_bp = Blueprint("agent", __name__)


def _clear_agent_math_session() -> None:
    session.pop("agent_write_pending", None)
    session.pop("agent_math_answer", None)
    session.pop("agent_math_text", None)


def _issue_agent_math_challenge(command_text: str) -> str:
    """两位数 × 两位数，执行写指令前必须答对。"""
    a = random.randint(10, 99)
    b = random.randint(10, 99)
    session["agent_write_pending"] = command_text
    session["agent_math_answer"] = str(a * b)
    session["agent_math_text"] = f"{a} × {b} = ?"
    return session["agent_math_text"]


def _preview_for_parsed(parsed_list: list[dict]) -> list[str]:
    lines = []
    for parsed in parsed_list:
        text = describe_parsed(parsed)
        raw_id = parsed.get("system_id")
        if raw_id:
            sid = normalize_system_id(str(raw_id))
            item = Item.query.filter_by(system_id=sid, is_deleted=False).first() if sid else None
            if not item:
                text = f"{text}（编号不存在或已删除）"
        lines.append(text)
    return lines


def _classify_command_lines(commands: list[str]) -> tuple[list[str], list[str], list[str], str | None]:
    show_cmds: list[str] = []
    readonly_cmds: list[str] = []
    write_cmds: list[str] = []
    for raw in commands or []:
        line = (raw or "").strip()
        if not line or line.startswith("#"):
            continue
        parsed_list, err = parse_command_lines(line)
        if err or not parsed_list:
            return [], [], [], err or f"无法解析：{line}"
        parsed = parsed_list[0]
        if parsed.get("op") == "show":
            show_cmds.append(line)
        elif is_readonly_op(parsed):
            readonly_cmds.append(line)
        else:
            write_cmds.append(line)
    if len(write_cmds) > AGENT_MAX_LINES:
        return [], [], [], f"一次最多提案 {AGENT_MAX_LINES} 条写指令，请拆开"
    return show_cmds, readonly_cmds, write_cmds, None


def _load_show_items(show_ids: list[str]) -> tuple[list[Item], list[str]]:
    items: list[Item] = []
    found: list[str] = []
    for raw in show_ids:
        sid = normalize_system_id(raw) or raw
        item = Item.query.filter_by(system_id=sid, is_deleted=False).first()
        if item:
            items.append(item)
            found.append(item.system_id)
    return items, found


def _resolve_show(show_cmds: list[str]) -> tuple[list[Item], list[str], str]:
    ids: list[str] = []
    result_text = ""
    if show_cmds:
        parsed_list, err = parse_command_lines("\n".join(show_cmds))
        if not err and parsed_list:
            result = run_parsed_list(parsed_list, source="agent", command_text="\n".join(show_cmds))
            result_text = result.as_response()
            for sid in result.show_ids:
                if sid not in ids:
                    ids.append(sid)
    items, found = _load_show_items(ids)
    return items, found, result_text


def _run_readonly_lines(lines: list[str]) -> str:
    if not lines:
        return ""
    parsed_list, err = parse_command_lines("\n".join(lines), max_lines=AGENT_MAX_LINES)
    if err or not parsed_list:
        return f"ERR {err or '无法解析只读指令'}"
    result = run_parsed_list(parsed_list, source="agent", command_text="\n".join(lines))
    return result.as_response()


def _item_template_context():
    return {
        "tri_state_options": TRI_STATE_OPTIONS,
        "listed_status_options": LISTED_STATUS_DISPLAY,
        "sold_status_options": SOLD_STATUS_DISPLAY,
        "deal_status_options": DEAL_STATUS_DISPLAY,
        "repair_status_options": REPAIR_STATUS_OPTIONS,
        "handling_method_options": HANDLING_METHOD_OPTIONS,
        "owner_options": OWNER_OPTIONS,
        "default_owner": DEFAULT_OWNER,
    }


def _render_agent(agent_result=None, request_text="", show_items=None, show_ids=None):
    return render_template(
        "agent/index.html",
        default_model="flash",
        default_thinking=False,
        agent_result=agent_result,
        request_text=request_text or (agent_result or {}).get("request_text", ""),
        show_items=show_items or [],
        show_ids=show_ids or [],
        math_challenge=session.get("agent_math_text", ""),
        **_item_template_context(),
    )


def _execute_locked_writes(command_text: str):
    """确认后的 Agent 执行通道：签发并立即消耗令牌，再跑锁定原文。"""
    token = issue_confirm_token(command_text, source="agent")
    ok, err = consume_confirm_token(token, command_text)
    if not ok:
        from app.commands.result import CommandResult

        return CommandResult(False, err or "写指令请先确认")
    parsed_list, parse_err = parse_command_lines(command_text, max_lines=AGENT_MAX_LINES)
    if parse_err or not parsed_list:
        from app.commands.result import CommandResult

        return CommandResult(False, parse_err or "无法解析指令")
    return run_parsed_list(parsed_list, source="agent", command_text=command_text)


@agent_bp.route("/agent", methods=["GET"])
def agent_page():
    show_raw = (request.args.get("show") or "").strip()
    show_items, show_ids = ([], [])
    if show_raw:
        raw_ids = show_raw.replace(",", " ").split()
        show_items, show_ids = _load_show_items(raw_ids)
    return _render_agent(show_items=show_items, show_ids=show_ids)


@agent_bp.route("/agent/run", methods=["POST"])
def agent_run():
    request_text = (request.form.get("request_text") or "").strip()
    model_choice = (request.form.get("model") or "flash").strip().lower()
    thinking = (request.form.get("thinking") or "0") == "1"
    if model_choice not in ("flash", "pro"):
        model_choice = "flash"

    _clear_agent_math_session()
    result = run_agent(request_text, model_choice=model_choice, thinking=thinking)
    cmds = result.proposed_commands or []
    show_cmds, readonly_cmds, write_cmds, split_err = _classify_command_lines(cmds)
    trace = [{"kind": s.kind, "text": s.text, "meta": s.meta} for s in result.trace]

    show_items: list[Item] = []
    show_ids: list[str] = []
    readonly_result = ""
    preview_lines: list[str] = []
    warnings: list[str] = []
    proposed_error = split_err or ""

    if result.ok and not split_err:
        show_items, show_ids, _show_text = _resolve_show(show_cmds)
        readonly_result = _run_readonly_lines(readonly_cmds)
        if write_cmds:
            parsed_writes, write_err = parse_command_lines(
                "\n".join(write_cmds), max_lines=AGENT_MAX_LINES
            )
            if write_err or not parsed_writes:
                proposed_error = write_err or "写指令无法解析"
                write_cmds = []
            else:
                preview_lines = _preview_for_parsed(parsed_writes)
                warnings = high_risk_warnings(parsed_writes)

    payload = {
        "ok": result.ok,
        "error": result.error,
        "model": result.model,
        "model_choice": model_choice,
        "thinking": result.thinking,
        "request_text": request_text,
        "reply": result.reply,
        "reply_display": result.reply_display,
        "proposed_commands": write_cmds,
        "proposed_text": "\n".join(write_cmds),
        "proposed_preview": preview_lines,
        "proposed_warnings": warnings,
        "proposed_error": proposed_error,
        "readonly_result": readonly_result,
        "show_commands": show_cmds,
        "trace": trace,
        "show_items": show_items,
        "show_ids": show_ids,
        "execute_result": "",
        "execute_ok": None,
    }

    if not result.ok:
        _clear_agent_math_session()
        flash(result.error or t("agent.run_failed"), "danger")
    elif proposed_error:
        _clear_agent_math_session()
        flash(proposed_error, "danger")
    elif write_cmds:
        _issue_agent_math_challenge("\n".join(write_cmds))
    else:
        _clear_agent_math_session()

    return _render_agent(payload, request_text, show_items, show_ids)


@agent_bp.route("/agent/execute", methods=["POST"])
def agent_execute():
    command_text = normalize_command_text(request.form.get("command_text") or "")
    request_text = (request.form.get("request_text") or "").strip()
    model_choice = (request.form.get("model_choice") or "flash").strip().lower()
    keep_show = (request.form.get("keep_show_ids") or "").strip().split()
    math_answer = (request.form.get("math_answer") or "").strip()

    show_cmds, readonly_cmds, write_cmds, split_err = _classify_command_lines(
        [ln.strip() for ln in command_text.splitlines() if ln.strip()]
    )
    effective_text = "\n".join(write_cmds)

    show_items, show_ids = ([], [])
    if keep_show:
        show_items, show_ids = _load_show_items(keep_show)

    parsed_writes = []
    preview_lines: list[str] = []
    warnings: list[str] = []
    if write_cmds and not split_err:
        parsed_writes, _ = parse_command_lines(effective_text, max_lines=AGENT_MAX_LINES)
        if parsed_writes:
            preview_lines = _preview_for_parsed(parsed_writes)
            warnings = high_risk_warnings(parsed_writes)

    fallback = {
        "ok": True,
        "error": "",
        "model": "",
        "model_choice": model_choice if model_choice in ("flash", "pro") else "flash",
        "thinking": False,
        "request_text": request_text,
        "reply": "",
        "reply_display": "",
        "proposed_commands": write_cmds,
        "proposed_text": effective_text,
        "proposed_preview": preview_lines,
        "proposed_warnings": warnings,
        "proposed_error": split_err or "",
        "readonly_result": "",
        "show_commands": show_cmds,
        "trace": [],
        "show_items": show_items,
        "show_ids": show_ids,
        "execute_result": "",
        "execute_ok": None,
    }

    if (request.form.get("confirm") or "").strip() != "1":
        return _render_agent(fallback, request_text, show_items, show_ids)

    if split_err:
        flash(split_err, "danger")
        return _render_agent(fallback, request_text, show_items, show_ids)

    if not effective_text:
        _clear_agent_math_session()
        return _render_agent(fallback, request_text, show_items, show_ids)

    locked = session.get("agent_write_pending") or ""
    # 人可以删改原文；一旦与锁定原文不同，重新出题，不执行
    if locked != effective_text:
        _issue_agent_math_challenge(effective_text)
        fallback["proposed_text"] = effective_text
        fallback["proposed_commands"] = write_cmds
        flash("指令原文已改，请重新验证后再确认。", "danger")
        return _render_agent(fallback, request_text, show_items, show_ids)

    if not session.get("agent_math_answer"):
        _issue_agent_math_challenge(effective_text)
        return _render_agent(fallback, request_text, show_items, show_ids)

    if math_answer != session.get("agent_math_answer", ""):
        flash_t("agent.math_wrong", "danger")
        return _render_agent(fallback, request_text, show_items, show_ids)

    parsed_list, err = parse_command_lines(effective_text, max_lines=AGENT_MAX_LINES)
    if err:
        flash(err, "danger")
        fallback["proposed_error"] = err
        return _render_agent(fallback, request_text, show_items, show_ids)

    assert parsed_list is not None
    if all(is_readonly_op(p) for p in parsed_list):
        _clear_agent_math_session()
        return _render_agent(fallback, request_text, show_items, show_ids)

    result = _execute_locked_writes(effective_text)
    _clear_agent_math_session()
    fallback["proposed_commands"] = []
    fallback["proposed_text"] = ""
    fallback["execute_result"] = result.as_response()
    fallback["execute_ok"] = result.ok
    if show_ids:
        show_items, show_ids = _load_show_items(show_ids)
        fallback["show_items"] = show_items
        fallback["show_ids"] = show_ids
    if not result.ok:
        flash(result.as_response(), "danger")
        fallback["proposed_commands"] = write_cmds
        fallback["proposed_text"] = effective_text
        _issue_agent_math_challenge(effective_text)
        return _render_agent(fallback, request_text, show_items, show_ids)

    flash(result.as_response(), "success")
    return _render_agent(fallback, request_text, show_items, show_ids)
