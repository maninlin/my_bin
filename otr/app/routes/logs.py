from flask import Blueprint, abort, render_template, request

from app.services.auth import get_logged_in_user
from app.services.legacy_names import is_legacy_log_user
from app.services.operation_log import (
    filter_log_entries,
    list_log_dates,
    list_operators,
    read_log_entries,
)

logs_bp = Blueprint("logs", __name__)
LOGS_VIEWER_USER = "我"


def _can_view_logs() -> bool:
    account = get_logged_in_user(request)
    return bool(account and is_legacy_log_user(account.get("user")))


@logs_bp.route("/logs")
def view_logs():
    if not _can_view_logs():
        abort(403)

    dates = list_log_dates()
    date_arg = request.args.get("date")
    show_all_dates = date_arg == "all"

    if show_all_dates:
        selected_date = ""
        entries_source = read_log_entries(None)
    elif date_arg and date_arg in dates:
        selected_date = date_arg
        entries_source = read_log_entries(selected_date)
    elif dates:
        selected_date = dates[0]
        entries_source = read_log_entries(selected_date)
    else:
        selected_date = ""
        entries_source = []

    operator = (request.args.get("operator") or "").strip()
    keyword = (request.args.get("q") or "").strip()
    operators = list_operators(read_log_entries(None))
    entries = filter_log_entries(entries_source, operator=operator or None, keyword=keyword or None)

    return render_template(
        "logs/view.html",
        entries=entries,
        dates=dates,
        operators=operators,
        selected_date=selected_date,
        show_all_dates=show_all_dates,
        selected_operator=operator,
        keyword=keyword,
        total_count=len(entries),
    )
