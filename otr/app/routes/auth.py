from urllib.parse import urlparse

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, session, url_for

from app.i18n import flash_t, t

from app.services.access import ACCESS_FULL, parse_access
from app.services.auth import (
    COOKIE_MAX_AGE_LIMITED,
    clear_auth_cookies,
    find_account,
    get_logged_in_user,
    is_authenticated,
    set_auth_cookies,
    update_own_account,
)
from app.services.login_captcha import issue_captcha, render_captcha_png, verify_captcha
from app.services.operation_log import append_operation_log

auth_bp = Blueprint("auth", __name__)

COURTESY_MESSAGE = (
    "你好，谢谢你访问！比较有一个请求，请您不要将网站地址和账号密码给任何一个您以外的其他人，谢谢您！"
)


def _safe_next_url(target: str | None) -> str:
    if not target:
        return url_for("items.list_items")
    parsed = urlparse(target)
    if parsed.scheme or parsed.netloc:
        return url_for("items.list_items")
    if not target.startswith("/") or target.startswith("//"):
        return url_for("items.list_items")
    return target


def _finish_login(account: dict, next_url: str | None):
    append_operation_log(str(account.get("user", "未知")), "登录")
    resp = redirect(_safe_next_url(next_url))
    if parse_access(account) < ACCESS_FULL:
        return set_auth_cookies(resp, account, max_age=COOKIE_MAX_AGE_LIMITED)
    return set_auth_cookies(resp, account)


@auth_bp.route("/login/captcha")
def login_captcha():
    """返回验证码 PNG；每次请求刷新题目。"""
    a, b, _, op = issue_captcha()
    png = render_captcha_png(a, b, op)
    resp = Response(png, mimetype="image/png")
    resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    resp.headers["Pragma"] = "no-cache"
    return resp


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if is_authenticated(request):
        return redirect(_safe_next_url(request.args.get("next")))

    if request.method == "POST":
        step = (request.form.get("step") or "credentials").strip()
        next_url = request.form.get("next") or request.args.get("next")

        # access < 5：礼貌确认后再真正写登录 cookie
        if step == "courtesy_confirm":
            pending = session.pop("pending_login", None)
            if not isinstance(pending, dict):
                flash_t("auth.please_relogin", "danger")
                return render_template("login.html")
            account = find_account(
                str(pending.get("user", "")),
                str(pending.get("pswd", "")),
            )
            if not account or parse_access(account) >= ACCESS_FULL:
                flash_t("auth.please_relogin", "danger")
                return render_template("login.html")
            return _finish_login(account, next_url)

        captcha_raw = request.form.get("acc_c", "")
        username = request.form.get("acc_a", "").strip()
        password = request.form.get("acc_b", "").strip()
        if not verify_captcha(captcha_raw):
            session.pop("pending_login", None)
            flash_t("auth.captcha_wrong", "danger")
            return render_template(
                "login.html",
                form_username=username,
                form_password=password,
            )

        account = find_account(username, password)
        if not account:
            session.pop("pending_login", None)
            flash_t("auth.bad_credentials", "danger")
            return render_template(
                "login.html",
                form_username=username,
                form_password=password,
            )

        if parse_access(account) < ACCESS_FULL:
            session["pending_login"] = {
                "user": str(account.get("user", "")),
                "pswd": str(account.get("pswd", "")),
            }
            return render_template(
                "login.html",
                show_courtesy=True,
                courtesy_message=COURTESY_MESSAGE,
                next_url=next_url or "",
            )

        session.pop("pending_login", None)
        return _finish_login(account, next_url)

    session.pop("pending_login", None)
    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.pop("pending_login", None)
    resp = redirect(url_for("auth.login"))
    return clear_auth_cookies(resp)


@auth_bp.route("/account/profile", methods=["POST"])
def update_profile():
    """当前用户修改自己的用户名与密码。"""
    account = get_logged_in_user(request)
    if not account:
        return jsonify({"ok": False, "error": t("common.not_logged_in")}), 401

    if request.is_json:
        payload = request.get_json(silent=True) or {}
        new_user = str(payload.get("new_user") or "").strip()
        new_pswd = str(payload.get("new_pswd") or "")
    else:
        new_user = (request.form.get("new_user") or "").strip()
        new_pswd = request.form.get("new_pswd") or ""

    updated, err = update_own_account(
        str(account.get("user", "")),
        str(account.get("pswd", "")),
        new_user,
        new_pswd,
    )
    if not updated:
        return jsonify({"ok": False, "error": err or t("auth.profile_update_failed")}), 400

    old_name = str(account.get("user", ""))
    new_name = str(updated.get("user", ""))
    pswd_changed = str(updated.get("pswd", "")) != str(account.get("pswd", ""))
    parts = []
    if old_name != new_name:
        parts.append(f"用户名 {old_name} → {new_name}")
    if pswd_changed:
        parts.append("密码已更新")
    append_operation_log(
        new_name, "修改账号：" + ("；".join(parts) if parts else "已保存")
    )

    resp = jsonify({"ok": True, "user": new_name, "message": t("common.saved")})
    cookie_age = (
        COOKIE_MAX_AGE_LIMITED if parse_access(updated) < ACCESS_FULL else None
    )
    set_auth_cookies(resp, updated, max_age=cookie_age)
    return resp
