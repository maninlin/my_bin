"""DeepSeek Agent：工具查库 + 最终指令提案。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

from app.agent.client import get_openai_client, resolve_model
from app.agent.prompts import build_system_prompt, extract_commands_block, strip_commands_block
from app.agent.tools import TOOLS, dispatch_tool

MAX_ROUNDS = 20
SOFT_STOP_REMAINING = 3

_SOFT_STOP_MSG = (
    "【系统】工具轮次将尽。请立即停止调用 run_command。"
    "根据已有结果输出最终 <<<COMMANDS>>>（展示用 /show，改数据用 /edit 等）。"
)

_FORCE_FINISH_MSG = (
    "【系统】工具轮次已用尽。禁止再调用工具。"
    "请仅根据上文结果输出最终 <<<COMMANDS>>>；若无法确定则不要编造编号。"
)


@dataclass
class AgentTraceStep:
    kind: str
    text: str
    meta: dict = field(default_factory=dict)


@dataclass
class AgentRunResult:
    ok: bool
    error: str = ""
    model: str = ""
    thinking: bool = False
    reply: str = ""
    reply_display: str = ""
    proposed_commands: list[str] = field(default_factory=list)
    trace: list[AgentTraceStep] = field(default_factory=list)


def _message_to_dict(message) -> dict:
    data: dict = {"role": "assistant", "content": message.content}
    reasoning = getattr(message, "reasoning_content", None)
    if reasoning:
        data["reasoning_content"] = reasoning
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        data["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {
                    "name": tc.function.name,
                    "arguments": tc.function.arguments or "{}",
                },
            }
            for tc in tool_calls
        ]
    return data


def _chat_once(messages, *, model: str, thinking: bool, allow_tools: bool):
    thinking_type = "enabled" if thinking else "disabled"
    kwargs = {
        "model": model,
        "messages": messages,
        "extra_body": {"thinking": {"type": thinking_type}},
    }
    if allow_tools:
        kwargs["tools"] = TOOLS
    if thinking:
        kwargs["reasoning_effort"] = "high"
    return get_openai_client().chat.completions.create(**kwargs)


def _append_trace(trace: list[AgentTraceStep], message) -> tuple[str, list]:
    reasoning = getattr(message, "reasoning_content", None) or ""
    content = message.content or ""
    tool_calls = message.tool_calls or []
    if reasoning:
        trace.append(AgentTraceStep(kind="assistant", text=reasoning, meta={"part": "thinking"}))
    if content:
        trace.append(AgentTraceStep(kind="assistant", text=content, meta={"part": "content"}))
    return content, tool_calls


def _run_tools(messages: list[dict], trace: list[AgentTraceStep], tool_calls) -> None:
    for tc in tool_calls:
        args = tc.function.arguments or "{}"
        result_text = dispatch_tool(tc.function.name, args)
        try:
            arg_preview = json.loads(args)
        except Exception:
            arg_preview = {"raw": args}
        trace.append(
            AgentTraceStep(
                kind="tool",
                text=result_text,
                meta={"name": tc.function.name, "arguments": arg_preview},
            )
        )
        messages.append({"role": "tool", "tool_call_id": tc.id, "content": result_text})


def _final(content: str, *, model: str, thinking: bool, trace: list[AgentTraceStep]) -> AgentRunResult:
    return AgentRunResult(
        ok=True,
        model=model,
        thinking=thinking,
        reply=content,
        reply_display=strip_commands_block(content),
        proposed_commands=extract_commands_block(content),
        trace=trace,
    )


def _force_finish(messages, *, model: str, thinking: bool, trace: list[AgentTraceStep]) -> AgentRunResult:
    messages.append({"role": "user", "content": _FORCE_FINISH_MSG})
    try:
        response = _chat_once(messages, model=model, thinking=thinking, allow_tools=False)
        message = response.choices[0].message
        messages.append(_message_to_dict(message))
        content, _ = _append_trace(trace, message)
        return _final(content or "", model=model, thinking=thinking, trace=trace)
    except Exception as exc:
        return AgentRunResult(
            ok=False,
            error=f"工具轮次已尽，且收尾失败：{exc}",
            model=model,
            thinking=thinking,
            trace=trace,
        )


def _run_loop(messages: list[dict], *, model: str, thinking: bool) -> AgentRunResult:
    trace: list[AgentTraceStep] = []
    soft_stop_sent = False
    try:
        for round_idx in range(MAX_ROUNDS):
            response = _chat_once(messages, model=model, thinking=thinking, allow_tools=True)
            message = response.choices[0].message
            messages.append(_message_to_dict(message))
            content, tool_calls = _append_trace(trace, message)
            if not tool_calls:
                return _final(content, model=model, thinking=thinking, trace=trace)
            _run_tools(messages, trace, tool_calls)
            remaining = MAX_ROUNDS - round_idx - 1
            if remaining <= SOFT_STOP_REMAINING and remaining > 0 and not soft_stop_sent:
                messages.append({"role": "user", "content": _SOFT_STOP_MSG})
                soft_stop_sent = True
                trace.append(AgentTraceStep(kind="assistant", text=_SOFT_STOP_MSG, meta={"part": "soft_stop"}))
        return _force_finish(messages, model=model, thinking=thinking, trace=trace)
    except Exception as exc:
        return AgentRunResult(
            ok=False,
            error=f"DeepSeek 调用失败：{exc}",
            model=model,
            thinking=thinking,
            trace=trace,
        )


def run_agent(
    user_request: str,
    *,
    model_choice: str = "flash",
    thinking: bool = False,
) -> AgentRunResult:
    request = (user_request or "").strip()
    if not request:
        return AgentRunResult(ok=False, error="请输入需求")
    try:
        model = resolve_model(model_choice)
        get_openai_client()
    except Exception as exc:
        return AgentRunResult(ok=False, error=str(exc))
    messages = [
        {"role": "system", "content": build_system_prompt()},
        {"role": "user", "content": request},
    ]
    return _run_loop(messages, model=model, thinking=thinking)
