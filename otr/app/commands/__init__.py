"""斜杠指令系统：解析与执行（指令页 / API 用）。"""

from app.commands.describe import describe_command_text, high_risk_warnings, is_readonly_op
from app.commands.executor import parse_command_lines, run_command_text, run_parsed_list
from app.commands.result import CommandResult

__all__ = [
    "CommandResult",
    "describe_command_text",
    "high_risk_warnings",
    "is_readonly_op",
    "parse_command_lines",
    "run_command_text",
    "run_parsed_list",
]
