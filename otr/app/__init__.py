from flask import Flask, jsonify, redirect, request, url_for
from flask_sqlalchemy import SQLAlchemy

from config import make_config
from app.services.auth import ensure_pswd_file, get_logged_in_user, is_authenticated

db = SQLAlchemy()


def create_app(instance_key: str = "otr", *, instance_spec: dict | None = None):
    """创建一套完全独立的出入库应用（独立库、图片、日志、备份、登录态）。

    instance_spec：可选，用于外部实例（如副库 publicwhs），须含 data_root、url_mount。
    """
    app = Flask(__name__, static_url_path="/static")
    app.config.from_mapping(make_config(instance_key, spec=instance_spec))

    db.init_app(app)

    from app.agent.routes import agent_bp
    from app.commands.routes import commands_bp
    from app.routes.auth import auth_bp
    from app.routes.items import items_bp
    from app.routes.logs import logs_bp
    from app.routes.recycle import recycle_bp
    from app.routes.gallery_quick import gallery_quick_bp
    from app.routes.observe import observe_bp
    from app.routes.todos import todos_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(items_bp)
    app.register_blueprint(logs_bp)
    app.register_blueprint(recycle_bp)
    app.register_blueprint(commands_bp)
    app.register_blueprint(todos_bp)
    app.register_blueprint(agent_bp)
    app.register_blueprint(observe_bp)
    app.register_blueprint(gallery_quick_bp)

    @app.before_request
    def otr_firstpaint():
        from app.otr_firstpaint import maybe_firstpaint

        return maybe_firstpaint()

    @app.before_request
    def require_login():
        if request.endpoint == "static":
            return None
        if request.endpoint in ("auth.login", "auth.login_captcha"):
            return None
        if is_authenticated(request):
            return None

        if (
            request.accept_mimetypes.best == "application/json"
            or request.headers.get("X-Requested-With") == "XMLHttpRequest"
        ):
            from app.i18n import t

            return jsonify({"error": t("common.not_logged_in")}), 401

        next_url = request.full_path if request.query_string else request.path
        if next_url.endswith("?") and not request.query_string:
            next_url = request.path
        # DispatcherMiddleware 下 script_root 为 /otr、/mypen、/publicwhs 等
        if next_url.startswith("/") and not next_url.startswith(request.script_root):
            next_url = (request.script_root or "") + next_url
        return redirect(url_for("auth.login", next=next_url))

    @app.before_request
    def require_access():
        if request.endpoint in ("static", "auth.login", "auth.login_captcha"):
            return None
        if not is_authenticated(request):
            return None
        from app.services.access import enforce_access_or_abort

        return enforce_access_or_abort()

    @app.context_processor
    def inject_globals():
        from app.i18n import buttons_for_js, get_locale, messages_for_js, t, tb
        from app.services.access import (
            can_open_nav,
            can_quick_gallery,
            can_write,
            get_request_access,
            has_full_access,
        )

        account = get_logged_in_user(request)
        user_access = get_request_access() if account else 0
        write_ok = can_write(account) if account else False
        full_nav = can_open_nav(account) if account else False
        quick_gallery = can_quick_gallery(account) if account else False

        todo_owner_options = {}
        if write_ok:
            from app.models import TODO_OWNER_OPTIONS

            todo_owner_options = TODO_OWNER_OPTIONS

        return {
            "logged_in_user": account.get("user") if account else None,
            "user_access": user_access,
            "can_write": write_ok,
            "can_full_nav": full_nav,
            "can_quick_gallery": quick_gallery,
            "has_full_access": has_full_access(account) if account else False,
            "instance_key": app.config["INSTANCE_KEY"],
            "app_brand": app.config.get("APP_BRAND") or "出入库系统",
            "app_root": request.script_root or app.config["URL_MOUNT"],
            "todo_owner_options": todo_owner_options,
            "t": t,
            "tb": tb,
            "ui_locale": get_locale(),
            "i18n_messages": messages_for_js(),
            "i18n_buttons": buttons_for_js(),
        }

    @app.after_request
    def persist_ui_locale(response):
        from app.i18n import locale_cookie_name
        from app.i18n.messages import SUPPORTED_LOCALES

        lang = (request.args.get("lang") or "").strip().lower()
        if lang in SUPPORTED_LOCALES:
            response.set_cookie(
                locale_cookie_name(),
                lang,
                max_age=365 * 24 * 60 * 60,
                path=app.config.get("COOKIE_PATH") or "/",
            )
        return response

    with app.app_context():
        db.create_all()
        from app.services.schema import ensure_schema
        from app.services.id_gen import ensure_counter, ensure_image_counter
        from app.services.gallery import ensure_img_dir
        from app.services.user_backup import ensure_user_backup_dir
        from app.services.operation_log import ensure_logs_dir

        ensure_pswd_file()
        ensure_schema()
        ensure_counter()
        ensure_image_counter()
        ensure_img_dir()
        ensure_user_backup_dir()
        ensure_logs_dir()

    return app
