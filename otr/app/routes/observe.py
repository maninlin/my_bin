"""快捷观察页：紧凑列表 + 行内下一步 / 编辑。"""

from flask import Blueprint, jsonify, render_template, request

from app import db
from app.i18n import t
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
from app.services.item_actions import parse_price, run_action
from app.services.quick_observe import (
    build_observe_page_rows,
    observe_row_from_item,
    observe_row_to_dict,
)
from app.services.undo_manager import (
    create_undo_backup,
    item_snapshot,
    restore_item_from_snapshot,
    set_last_operation_text,
    delete_backup_file,
)
from app.services.observe_undo import (
    pop_observe_next_undo,
    store_observe_next_undo,
)

observe_bp = Blueprint("observe", __name__)


def _parse_optional_enum(value: str, allowed: dict):
    if not value:
        return None
    return value if value in allowed else None


def _item_or_404(system_id: str) -> Item:
    return Item.query.filter_by(system_id=system_id, is_deleted=False).first_or_404()


def _row_payload(item: Item) -> dict:
    return observe_row_to_dict(observe_row_from_item(item))


def _item_card_context():
    return {
        "owner_options": OWNER_OPTIONS,
        "default_owner": DEFAULT_OWNER,
        "tri_state_options": TRI_STATE_OPTIONS,
        "listed_status_options": LISTED_STATUS_DISPLAY,
        "sold_status_options": SOLD_STATUS_DISPLAY,
        "deal_status_options": DEAL_STATUS_DISPLAY,
        "repair_status_options": REPAIR_STATUS_OPTIONS,
        "handling_method_options": HANDLING_METHOD_OPTIONS,
    }


def _page_context(rows=None):
    if rows is None:
        rows = build_observe_page_rows()
    return {
        "observe_rows": rows,
        "expand_system_id": (request.args.get("expand") or "").strip(),
        **_item_card_context(),
    }


@observe_bp.route("/observe")
def observe_page():
    return render_template("observe/index.html", **_page_context())


@observe_bp.route("/observe/<system_id>/card")
def observe_card(system_id):
    item = _item_or_404(system_id)
    return render_template("observe/_item_card.html", item=item, **_item_card_context())


@observe_bp.route("/observe/<system_id>/row")
def observe_row(system_id):
    item = _item_or_404(system_id)
    return jsonify({"ok": True, "row": _row_payload(item)})


@observe_bp.route("/observe/<system_id>/next", methods=["POST"])
def observe_next(system_id):
    item = _item_or_404(system_id)

    row_before = observe_row_from_item(item)
    if not row_before.next_action:
        return jsonify({"ok": False, "error": t("observe.no_next")}), 400
    if item.is_suspended and row_before.next_action != "unsuspend":
        return jsonify({"ok": False, "error": t("observe.need_unsuspend")}), 400

    snapshot = item_snapshot(item)
    backup_path = create_undo_backup()
    ok, msg = run_action(item, row_before.next_action)
    if not ok:
        db.session.rollback()
        if backup_path:
            delete_backup_file(backup_path.name)
        return jsonify({"ok": False, "error": msg}), 400

    db.session.commit()
    store_observe_next_undo(
        item.system_id,
        snapshot,
        backup_path.name if backup_path else None,
    )
    set_last_operation_text(f"观察页 {item.system_id}：{msg}")
    payload = {"ok": True, "message": msg, "row": _row_payload(item)}
    if row_before.next_action in ("stock_in", "me_received") and not item.is_onway:
        payload["left_onway"] = True
    # 取消搁置后仍返回本行数据，前端原地更新，不移出列表
    return jsonify(payload)


@observe_bp.route("/observe/<system_id>/undo-next", methods=["POST"])
def observe_undo_next(system_id):
    item = _item_or_404(system_id)
    entry = pop_observe_next_undo(system_id)
    if not entry:
        return jsonify({"ok": False, "error": t("observe.no_undo")}), 400

    snapshot = entry.get("snapshot")
    if not isinstance(snapshot, dict):
        return jsonify({"ok": False, "error": t("observe.undo_bad")}), 400

    create_undo_backup()
    restore_item_from_snapshot(item, snapshot)
    db.session.commit()

    backup_file = entry.get("backup_file")
    if isinstance(backup_file, str) and backup_file:
        delete_backup_file(backup_file)

    set_last_operation_text(f"观察页撤回 {item.system_id}")
    return jsonify({"ok": True, "message": t("observe.undone"), "row": _row_payload(item)})


@observe_bp.route("/observe/<system_id>/edit", methods=["POST"])
def observe_edit(system_id):
    item = _item_or_404(system_id)
    create_undo_backup()

    item.user_code = (request.form.get("user_code") or "").strip() or None
    item.name = (request.form.get("name") or "").strip() or None
    item.description = (request.form.get("description") or "").strip() or None
    owner = _parse_optional_enum(request.form.get("owner", ""), OWNER_OPTIONS)
    if owner is not None or request.form.get("owner", "") == "":
        item.owner = owner

    row = observe_row_from_item(item)
    if row.show_price:
        price = parse_price(request.form.get("list_price", ""))
        if price is not None:
            item.list_price = price
        elif request.form.get("list_price", "").strip() == "":
            item.list_price = None

    if row.show_repair_person:
        item.repair_person = (request.form.get("repair_person") or "").strip() or None

    db.session.commit()
    set_last_operation_text(f"观察页编辑 {item.system_id}")
    return jsonify({"ok": True, "message": t("common.saved"), "row": _row_payload(item)})
