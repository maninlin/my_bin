"""指令 API：POST /dsl 。"""

from flask import Blueprint, Response, jsonify, request

from app.commands.confirm import consume_confirm_token, extract_request_token
from app.commands.describe import is_readonly_op
from app.commands.executor import parse_command_lines, run_parsed_list

commands_bp = Blueprint("commands_dsl", __name__)


def _extract_command_text() -> str:
    if request.is_json:
        data = request.get_json(silent=True) or {}
        return (data.get("command") or data.get("text") or "").strip()
    text = (request.form.get("command") or request.form.get("command_text") or "").strip()
    if text:
        return text
    if request.data:
        try:
            return request.get_data(as_text=True).strip()
        except Exception:
            pass
    return ""


def _dsl_response(result, *, status: int | None = None):
    body = result.as_response()
    code = status if status is not None else (200 if result.ok else 400)
    if request.args.get("format") == "json" or (
        request.accept_mimetypes.best == "application/json"
        and "text/plain" not in (request.accept_mimetypes or [])
    ):
        return jsonify({"ok": result.ok, "text": body, "readonly": result.readonly}), code
    return Response(body + "\n", mimetype="text/plain; charset=utf-8", status=code)


@commands_bp.route("/dsl", methods=["POST"])
def run_dsl():
    """
    执行斜杠指令。
    入参：JSON {"command":"/search …"} 或 form command=… 或纯文本 body。
    出参：默认 text/plain（OK/ERR）；?format=json 返回 JSON。
    只读可直接执行；写入必须带确认令牌。
    """
    from app.commands.result import CommandResult

    command = _extract_command_text()
    parsed_list, err = parse_command_lines(command)
    if err:
        return _dsl_response(CommandResult(False, err))
    assert parsed_list is not None

    readonly = all(is_readonly_op(p) for p in parsed_list)
    if not readonly:
        ok, token_err = consume_confirm_token(extract_request_token(), command)
        if not ok:
            return _dsl_response(CommandResult(False, token_err or "写指令请先确认"), status=403)

    result = run_parsed_list(parsed_list, source="dsl", command_text=command)
    return _dsl_response(result)
