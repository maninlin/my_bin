"""执行已解析的斜杠指令。"""

from __future__ import annotations

from app.commands import lookup, ops
from app.commands.describe import is_readonly_op
from app.commands.parser import parse_command
from app.commands.result import CommandResult

HELP_TEXT = """可用指令：
只读：/check /search /count /show /todo list /backup list /help
操作：/add /add onway /edit /do /zero /stock /onway /todo /todo done|reopen|delete /move /clear /undo /backup me|jin|restore /latestfresh 0
详情见 README.md
/show <系统编号…>  在指令页以商品列表卡片展示（仅系统编号）
/todo me|jin <内容>  添加待办；/todo list 查看待办；完成/重开/删除须用待办编号
/stock <系统编号>  路上商品入库；/onway <系统编号>  已入库商品返回路上
/latestfresh 0  把全部数据刷新为最新 onway（路上）语义
写入指令必须先经人确认。"""

PANEL_MAX_LINES = 30
AGENT_MAX_LINES = 20


def execute_parsed(parsed: dict) -> CommandResult:
    op = parsed["op"]

    if op == "help":
        return CommandResult(True, HELP_TEXT, readonly=True)

    if op == "check":
        return lookup.cmd_check(parsed["kind"], parsed["value"])

    if op == "show":
        return lookup.cmd_show(parsed.get("system_ids") or [])

    if op == "search":
        return lookup.cmd_search(parsed["stype"], parsed["keywords"], full=parsed.get("full", False))

    if op == "count":
        return lookup.cmd_count(parsed["stype"], parsed["keywords"])

    if op == "backup_list":
        return lookup.cmd_backup_list()

    if op == "todo_list":
        return lookup.cmd_todo_list(parsed.get("scope") or "open")

    if op == "add":
        return ops.cmd_add(
            parsed["user_num"],
            parsed["name"],
            parsed["desc"],
            parsed.get("owner"),
            onway=bool(parsed.get("onway")),
        )

    if op == "edit":
        return ops.cmd_edit(parsed["system_id"], parsed["field"], parsed["value"], parsed.get("extra") or [])

    if op == "do":
        return ops.cmd_do(parsed["system_id"], parsed["action"], parsed.get("args") or [])

    if op == "zero":
        return ops.cmd_zero(parsed["system_id"])

    if op == "stock":
        return ops.cmd_stock(parsed["system_id"])

    if op == "onway":
        return ops.cmd_onway(parsed["system_id"])

    if op == "todo_add":
        return ops.cmd_todo_add(parsed["owner"], parsed["content"])

    if op == "todo_done":
        return ops.cmd_todo_done(int(parsed["todo_id"]))

    if op == "todo_reopen":
        return ops.cmd_todo_reopen(int(parsed["todo_id"]))

    if op == "todo_delete":
        return ops.cmd_todo_delete(int(parsed["todo_id"]))

    if op == "undo":
        return ops.cmd_undo()

    if op == "backup_save":
        return ops.cmd_backup_save(parsed["who"])

    if op == "backup_restore":
        return ops.cmd_backup_restore(parsed["filename"])

    if op == "move":
        return ops.cmd_move(parsed["source"], parsed["target"])

    if op == "clear_luxbinall":
        return ops.cmd_clear_luxbinall()

    if op == "latestfresh":
        return ops.cmd_latestfresh(int(parsed.get("version", -1)))

    return CommandResult(False, f"未实现：{op}")


def parse_command_lines(
    text: str,
    *,
    max_lines: int | None = None,
) -> tuple[list[dict] | None, str | None]:
    """解析多行指令；成功返回 (parsed_list, None)。空行和 # 注释忽略。"""
    raw_lines = []
    for ln in (text or "").splitlines():
        cleaned = ln.strip()
        if not cleaned or cleaned.startswith("#"):
            continue
        raw_lines.append(cleaned)
    if not raw_lines:
        one = (text or "").strip()
        if not one or one.startswith("#"):
            return None, "请输入指令"
        raw_lines = [one]

    if max_lines is not None and len(raw_lines) > max_lines:
        return None, f"一次最多 {max_lines} 条指令，请拆开"

    parsed_list: list[dict] = []
    for idx, line in enumerate(raw_lines, 1):
        parsed, err = parse_command(line)
        if err:
            return None, f"第 {idx} 条：{err}"
        assert parsed is not None
        parsed_list.append(parsed)
    return parsed_list, None


def batch_kind(parsed_list: list[dict]) -> str:
    flags = [is_readonly_op(p) for p in parsed_list]
    if all(flags):
        return "readonly"
    if not any(flags):
        return "write"
    return "mixed"


def run_parsed_list(
    parsed_list: list[dict],
    *,
    source: str = "command",
    command_text: str = "",
) -> CommandResult:
    outputs: list[str] = []
    readonly = True
    show_ids: list[str] = []
    succeeded = 0
    for idx, parsed in enumerate(parsed_list, 1):
        result = execute_parsed(parsed)
        outputs.append(result.as_response())
        readonly = readonly and result.readonly
        if result.show_ids:
            for sid in result.show_ids:
                if sid not in show_ids:
                    show_ids.append(sid)
        if not result.ok:
            detail = "\n".join(outputs)
            msg = f"停在第 {idx} 条。已成功 {succeeded} 条。\n{detail}"
            failed = CommandResult(
                False,
                msg,
                readonly=readonly,
                show_ids=show_ids,
            )
            if not readonly:
                _log_write_batch(source, command_text, failed)
            return failed
        succeeded += 1
    if len(outputs) == 1:
        done = CommandResult(
            outputs[0].startswith("OK"),
            outputs[0],
            readonly=readonly,
            show_ids=show_ids,
        )
    else:
        done = CommandResult(True, "\n".join(outputs), readonly=readonly, show_ids=show_ids)
    if not readonly:
        _log_write_batch(source, command_text, done)
    return done


def _log_write_batch(source: str, command_text: str, result: CommandResult) -> None:
    try:
        from app.services.operation_log import log_current_operation

        status = "成功" if result.ok else "失败"
        text = (command_text or "").strip() or "(未记录原文)"
        log_current_operation(f"来源 {source}：{status}\n{text}")
    except Exception:
        pass


def run_command_text(
    text: str,
    *,
    source: str = "command",
    max_lines: int | None = None,
) -> CommandResult:
    """解析并执行单行/多行指令；遇错即停。"""
    parsed_list, err = parse_command_lines(text, max_lines=max_lines)
    if err:
        return CommandResult(False, err)
    assert parsed_list is not None
    return run_parsed_list(parsed_list, source=source, command_text=text)
