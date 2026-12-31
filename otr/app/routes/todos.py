"""待办提醒。"""

from datetime import datetime

from flask import Blueprint, redirect, render_template, request, url_for

from app import db
from app.i18n import flash_t
from app.models import TODO_OWNER_OPTIONS, Todo

todos_bp = Blueprint("todos", __name__)


def _safe_next_redirect():
    """回到来源页；DispatcherMiddleware 下补上 /otr 或 /mypen 前缀。"""
    next_url = (request.form.get("next") or "").strip()
    if next_url.startswith("/") and not next_url.startswith("//") and "://" not in next_url:
        root = request.script_root or ""
        if root and not next_url.startswith(root):
            next_url = root + next_url
        return redirect(next_url)

    ref = (request.referrer or "").strip()
    if ref:
        try:
            from urllib.parse import urlparse

            parsed = urlparse(ref)
            path = parsed.path or ""
            if path:
                return redirect(ref)
        except Exception:
            pass
    return redirect(url_for("todos.list_todos"))


@todos_bp.route("/todos")
def list_todos():
    todos = Todo.query.order_by(
        Todo.is_done.asc(), Todo.created_at.desc(), Todo.id.desc()
    ).all()
    return render_template(
        "todos/list.html",
        todos=todos,
        todo_owner_options=TODO_OWNER_OPTIONS,
        open_count=Todo.query.filter_by(is_done=False).count(),
        done_count=Todo.query.filter_by(is_done=True).count(),
    )


@todos_bp.route("/todos/add", methods=["POST"])
def add_todo():
    content = (request.form.get("content") or "").strip()
    owner = (request.form.get("owner") or "").strip()
    if not content:
        flash_t("todo.need_content", "danger")
        return _safe_next_redirect()
    if owner not in TODO_OWNER_OPTIONS:
        flash_t("todo.need_owner", "danger")
        return _safe_next_redirect()

    todo = Todo(content=content, owner=owner, is_done=False)
    db.session.add(todo)
    db.session.commit()
    flash_t("todo.added", "success", owner_label=TODO_OWNER_OPTIONS[owner])
    return _safe_next_redirect()


@todos_bp.route("/todos/<int:todo_id>/done", methods=["POST"])
def mark_done(todo_id):
    todo = Todo.query.get_or_404(todo_id)
    if not todo.is_done:
        todo.is_done = True
        todo.completed_at = datetime.utcnow()
        db.session.commit()
        flash_t("todo.marked_done", "success")
    return redirect(url_for("todos.list_todos"))


@todos_bp.route("/todos/<int:todo_id>/reopen", methods=["POST"])
def reopen_todo(todo_id):
    todo = Todo.query.get_or_404(todo_id)
    if todo.is_done:
        todo.is_done = False
        todo.completed_at = None
        db.session.commit()
        flash_t("todo.reopened", "success")
    return redirect(url_for("todos.list_todos"))


@todos_bp.route("/todos/<int:todo_id>/delete", methods=["POST"])
def delete_todo(todo_id):
    todo = Todo.query.get_or_404(todo_id)
    db.session.delete(todo)
    db.session.commit()
    flash_t("todo.deleted", "success")
    return redirect(url_for("todos.list_todos"))
