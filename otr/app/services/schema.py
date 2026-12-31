from sqlalchemy import inspect, text

from app import db


def ensure_schema():
    inspector = inspect(db.engine)
    if "items" not in inspector.get_table_names():
        return

    columns = {c["name"] for c in inspector.get_columns("items")}
    migrations = {
        "owner": "ALTER TABLE items ADD COLUMN owner VARCHAR(32)",
        "luxury_deleted_at": "ALTER TABLE items ADD COLUMN luxury_deleted_at DATETIME",
        "is_suspended": "ALTER TABLE items ADD COLUMN is_suspended BOOLEAN NOT NULL DEFAULT 0",
        "gallery_image_ids": "ALTER TABLE items ADD COLUMN gallery_image_ids TEXT",
        "is_me_photo": "ALTER TABLE items ADD COLUMN is_me_photo VARCHAR(32)",
        "onway": "ALTER TABLE items ADD COLUMN onway BOOLEAN NOT NULL DEFAULT 0",
    }
    with db.engine.begin() as conn:
        _migrate_legacy_lin_names(conn, columns)
        columns = {row[1] for row in conn.execute(text("PRAGMA table_info(items)"))}
        for col, sql in migrations.items():
            if col not in columns:
                conn.execute(text(sql))
        _migrate_system_id_to_8_digits(conn)
        _migrate_item_images(conn)
        _complete_me_photo_for_listed(conn)
        _backfill_stocked_at_for_existing(conn)
        _stock_in_suspended_pending(conn)
        _init_onway_from_stocked_at(conn)
        _normalize_legacy_item_values(conn)


def _migrate_legacy_lin_names(conn, columns: set[str]) -> None:
    """Keep old databases readable after 林/lin was renamed to 我/me."""
    if "is_lin_photo" in columns and "is_me_photo" not in columns:
        conn.execute(text("ALTER TABLE items RENAME COLUMN is_lin_photo TO is_me_photo"))
    elif "is_lin_photo" in columns and "is_me_photo" in columns:
        conn.execute(
            text(
                """
                UPDATE items
                SET is_me_photo = is_lin_photo
                WHERE (is_me_photo IS NULL OR is_me_photo = '')
                  AND is_lin_photo IS NOT NULL
                """
            )
        )


def _normalize_legacy_item_values(conn) -> None:
    inspector = inspect(db.engine)
    tables = set(inspector.get_table_names())
    if "items" in tables:
        columns = {c["name"] for c in inspector.get_columns("items")}
        updates = []
        if "owner" in columns:
            updates.append("UPDATE items SET owner = 'me' WHERE owner IN ('lin', '林')")
        if "handling_method" in columns:
            updates.append(
                "UPDATE items SET handling_method = 'me_list' WHERE handling_method = 'lin_list'"
            )
        for field in ("is_listed", "is_sold", "is_deal_closed"):
            if field in columns:
                updates.append(
                    f"UPDATE items SET {field} = 'no_need_me' WHERE {field} = 'no_need_lin'"
                )
        for sql in updates:
            conn.execute(text(sql))
    if "todos" in tables:
        todo_columns = {c["name"] for c in inspector.get_columns("todos")}
        if "owner" in todo_columns:
            conn.execute(text("UPDATE todos SET owner = 'me' WHERE owner IN ('lin', '林')"))


def _complete_me_photo_for_listed(conn):
    """已上架的商品一律视为我拍照已完成。"""
    inspector = inspect(db.engine)
    if "items" not in inspector.get_table_names():
        return
    columns = {c["name"] for c in inspector.get_columns("items")}
    if "is_me_photo" not in columns or "is_listed" not in columns:
        return
    conn.execute(
        text(
            """
            UPDATE items
            SET is_me_photo = 'yes'
            WHERE is_listed = 'yes'
              AND (is_me_photo IS NULL OR is_me_photo != 'yes')
            """
        )
    )


def _backfill_stocked_at_for_existing(conn):
    """一次性：已有商品补入库日期，避免被新「路上」逻辑扫进路上页。"""
    inspector = inspect(db.engine)
    if "items" not in inspector.get_table_names():
        return
    columns = {c["name"] for c in inspector.get_columns("items")}
    if "stocked_at" not in columns:
        return

    conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS schema_flags (
                name VARCHAR(64) PRIMARY KEY,
                applied_at DATETIME
            )
            """
        )
    )
    already = conn.execute(
        text("SELECT 1 FROM schema_flags WHERE name = 'backfill_stocked_at'")
    ).fetchone()
    if already:
        return

    conn.execute(
        text(
            """
            UPDATE items
            SET stocked_at = COALESCE(purchased_at, date(created_at))
            WHERE stocked_at IS NULL
            """
        )
    )
    conn.execute(
        text(
            """
            INSERT INTO schema_flags (name, applied_at)
            VALUES ('backfill_stocked_at', CURRENT_TIMESTAMP)
            """
        )
    )


def _stock_in_suspended_pending(conn):
    """搁置商品强制已入库：路上里的搁置项自动补 stocked_at。"""
    inspector = inspect(db.engine)
    if "items" not in inspector.get_table_names():
        return
    columns = {c["name"] for c in inspector.get_columns("items")}
    if "stocked_at" not in columns or "is_suspended" not in columns:
        return
    conn.execute(
        text(
            """
            UPDATE items
            SET stocked_at = COALESCE(purchased_at, date(created_at), date('now'))
            WHERE stocked_at IS NULL
              AND is_suspended = 1
            """
        )
    )


def _init_onway_from_stocked_at(conn):
    """一次性：按 stocked_at 推导 onway（无入库日且未搁置 → 路上）。"""
    inspector = inspect(db.engine)
    if "items" not in inspector.get_table_names():
        return
    columns = {c["name"] for c in inspector.get_columns("items")}
    if "onway" not in columns or "stocked_at" not in columns:
        return

    conn.execute(
        text(
            """
            CREATE TABLE IF NOT EXISTS schema_flags (
                name VARCHAR(64) PRIMARY KEY,
                applied_at DATETIME
            )
            """
        )
    )
    already = conn.execute(
        text("SELECT 1 FROM schema_flags WHERE name = 'init_onway_v0'")
    ).fetchone()
    if already:
        return

    conn.execute(
        text(
            """
            UPDATE items
            SET onway = 1
            WHERE stocked_at IS NULL
              AND (is_suspended IS NULL OR is_suspended = 0)
            """
        )
    )
    conn.execute(
        text(
            """
            UPDATE items
            SET onway = 0
            WHERE stocked_at IS NOT NULL
               OR is_suspended = 1
            """
        )
    )
    conn.execute(
        text(
            """
            INSERT INTO schema_flags (name, applied_at)
            VALUES ('init_onway_v0', CURRENT_TIMESTAMP)
            """
        )
    )


def _migrate_item_images(conn):
    inspector = inspect(db.engine)
    if "item_images" not in inspector.get_table_names():
        return
    columns = {c["name"] for c in inspector.get_columns("item_images")}
    if "image_number" not in columns:
        conn.execute(text("ALTER TABLE item_images ADD COLUMN image_number VARCHAR(10)"))
    conn.execute(
        text(
            """
            DELETE FROM item_images
            WHERE filename NOT GLOB 'img[0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9].*'
               OR image_number IS NULL
               OR length(image_number) != 10
            """
        )
    )


def _migrate_system_id_to_8_digits(conn):
    # 将旧五位编号补零迁移为八位编号（SQLite）。
    conn.execute(
        text(
            """
            UPDATE items
            SET system_id = printf('%08d', CAST(system_id AS INTEGER))
            WHERE length(system_id) < 8
              AND system_id GLOB '[0-9]*'
            """
        )
    )
