"""Agent 对话中的指令工具：只执行只读指令。"""

from __future__ import annotations

import json

from app.commands.describe import is_readonly_op
from app.commands.executor import AGENT_MAX_LINES, parse_command_lines, run_parsed_list

MAX_READONLY_BATCH = AGENT_MAX_LINES

RUN_COMMAND_TOOL = {
    "type": "function",
    "function": {
        "name": "run_command",
        "description": (
            "执行出入库系统的斜杠指令。"
            "对话中只能立即执行只读指令"
            "（/check /search /count /show /todo list /backup list /help）。"
            "command 可含多行，一次最多 "
            f"{MAX_READONLY_BATCH} 条。"
            "写指令在确认前一律拒绝，须放入最终 COMMANDS 等人确认后再执行。"
            "推荐先 /search 或 /count，需要详情再 full 或 /check。"
            "用户编号前缀用 /search user_num ^f 或 f*。"
            "整理待办前可先 /todo list 查看未完成项。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": (
                        "一条或多行以 / 开头的只读指令。\n"
                        "例：/search user_num ^f\n/todo list\n/show 00000015"
                    ),
                }
            },
            "required": ["command"],
        },
    },
}

# 兼容旧提示词里的工具名
READONLY_TOOL = {
    "type": "function",
    "function": {
        **RUN_COMMAND_TOOL["function"],
        "name": "readonly_command",
    },
}

TOOLS = [RUN_COMMAND_TOOL]


def run_readonly_tool(command: str) -> str:
    text = (command or "").strip()
    if not text:
        return "ERR 请提供 command"
    parsed_list, err = parse_command_lines(text, max_lines=MAX_READONLY_BATCH)
    if err:
        return f"ERR {err}"
    assert parsed_list is not None
    for parsed in parsed_list:
        if not is_readonly_op(parsed):
            return (
                "ERR 写指令须放入最终 COMMANDS，等人确认后再由 Agent 执行。"
                "对话中的工具不能执行写指令。"
            )
    result = run_parsed_list(parsed_list, source="agent-tool", command_text=text)
    return result.as_response()


def dispatch_tool(name: str, arguments_json: str) -> str:
    try:
        args = json.loads(arguments_json or "{}")
    except json.JSONDecodeError:
        return "ERR 工具参数不是合法 JSON"
    if name not in ("run_command", "readonly_command"):
        return f"ERR 未知工具：{name}"
    return run_readonly_tool(str(args.get("command") or ""))
