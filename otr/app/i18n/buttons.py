"""
出入库 — 按钮文字总表（中英）
================================

【用途】
集中存放按钮上的可见文字（含链接按钮、确认框上的是/否等），
与 `messages.py`（提示 / flash / 报错）分开，方便单独补英文。

【如何加英文】
1. 在下方 `EN` 字典里，用与 `ZH` 相同的 key 填入英文。
2. 缺 key 时运行时回退中文。
3. 带数量等占位符用 `{count}` 等，中英文名字必须一致。

【用法】
- 模板：`{{ tb('common.save') }}`
- Python：`from app.i18n import tb`
- 前端：`window.tb('common.edit')`（base.html 注入）

【命名】
`区域.动作`，例如 common.save / batch.submit / action.stock_in
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# 中文（默认）
# ---------------------------------------------------------------------------
ZH: dict[str, str] = {
    # ----- 通用 -----
    "common.save": "保存",
    "common.cancel": "取消",
    "common.confirm": "确认",
    "common.delete": "删除",
    "common.edit": "编辑",
    "common.done": "完成",
    "common.close": "关闭",
    "common.yes": "是的",
    "common.no": "不要",
    "common.ok": "好的",
    "common.search": "搜索",
    "common.clear": "清除",
    "common.export": "导出",
    "common.filter": "筛选",
    "common.reset": "重置",
    "common.prev_page": "上一页",
    "common.next_page": "下一页",
    "common.collapse": "收起",
    "common.add": "新增",
    "common.send": "发送",
    "common.execute": "执行",
    "common.logout": "退出",
    "common.load": "加载",
    "common.nav": "导航栏",
    "common.access": "访问",  # 登录提交
    "common.original": "原图",

    # ----- 确认框按钮（原 messages.dialog.* 中的按钮词） -----
    # 与提示标题 dialog.smart_title 不同：那边仍在 messages.py
    "dialog.yes": "是的",
    "dialog.no": "不要",
    "dialog.cancel": "取消",
    "dialog.ok": "好的",
    "dialog.close": "关闭",

    # ----- 撤回 FAB -----
    "undo": "撤回",
    "undo.confirm": "确定撤回？",

    # ----- 账号 / 登录 -----
    "auth.profile_save": "确认修改",
    "auth.login_confirm": "确认",  # 礼节页确认
    "auth.numpad_done": "完成",

    # ----- 列表 / 搜索 / 导出 -----
    "list.scroll_down": "往下！",
    "list.export_yellow": "导出",
    "export.download": "下载",
    "cmd.run": "执行指令",
    "cmd.unlock": "验证并显示确定执行",

    # ----- 新增 / 批量 -----
    "new.toggle_open": "新增商品",
    "new.toggle_close": "收起新增",
    "new.save": "保存",
    "batch.submit": "提交批量",
    "batch.clear": "清空批量",
    "batch.confirm": "确认",

    # ----- 卡片 / 详情 / 图册 -----
    "card.edit": "编辑",
    "card.expand_detail": "展开详情",
    "card.collapse_detail": "收起详情",
    "card.collapse": "收起",
    "card.save_detail": "保存详情",
    "gallery": "图册({count})",
    "gallery.open": "图册已展开",
    "gallery.finish_edit_to_close": "完成编辑以收起图册",
    "gallery.edit": "编辑",
    "gallery.collapse": "收起图册",
    "gallery.pick": "选择图片",
    "gallery.camera": "拍照",
    "gallery.delete_title": "删除",  # 缩略图删除 title

    # ----- 商品动作 -----
    "action.stock_in": "入库",
    "action.choose_handling": "选择处理方式",
    "action.set_price": "填写价格",
    "action.me_photo": "我拍照",
    "action.me_photo_done": "我拍照 ✓",
    "action.list": "上架",
    "action.list_done": "上架 ✓",
    "action.sell": "售出",
    "action.sell_done": "售出 ✓",
    "action.ship": "发货",
    "action.ship_done": "发货 ✓",
    "action.deal": "成交",
    "action.deal_done": "成交 ✓",
    "action.hand_xiao_mo": "交给小莫",
    "action.hand_xy": "交给 xy",
    "action.hand_other": "交给他人",
    "action.handed_done": "已交出 ✓",
    "action.need_repair": "需要维修",
    "action.send_repair": "寄出维修",
    "action.repair_done": "维修完毕",
    "action.suspend": "搁置",
    "action.unsuspend": "取消搁置",
    "action.reset_status": "状态复原",
    "action.return_onway": "返回路上",
    "action.restore_recycle": "从回收站返回",
    "action.to_recycle": "移入回收站",
    "action.to_luxury": "移入豪华回收站",
    "onway.delete": "删除",
    "onway.delete_confirm": "确定删除？",

    # ----- 备份 -----
    "backup.online": "线上备份",
    "backup.export": "导出备份",
    "backup.import": "导入备份",
    "backup.by_jin": "由靳备份",
    "backup.by_me": "由我备份",
    "backup.confirm": "确认备份",
    "backup.start_import": "开始导入",
    "backup.restore": "恢复到这个备份",

    # ----- 待办 -----
    "todo.fab": "待办",
    "todo.add": "新增",
    "todo.submit": "添加",
    "todo.enter": "进入待办页",
    "todo.me": "我的待办",
    "todo.jin": "靳的待办",
    "todo.mark_done": "已完成",
    "todo.reopen": "恢复未完成",
    "todo.delete": "删除",
    # 退出胶囊（宽屏 / 窄屏带用户名）
    "auth.logout": "退出",
    "auth.logout_named": "{name} 退出",

    # ----- 观察 / Agent / 快捷图册 -----
    "observe.fab": "快捷观察",
    "observe.enter": "进入观察",
    "observe.undo": "撤回",
    "observe.edit": "编辑",
    "observe.collapse": "收起",
    "observe.delete": "删除",
    "agent.send": "发送",
    "agent.execute": "执行",
    "qg.select_all": "全选",
    "qg.select_none": "取消全选",
    "qg.clear_batch": "清空本批",
    "qg.tag": "标注",
    "qg.untag": "清除所选标注",
    "qg.confirm": "确认写入图册",
}

# ---------------------------------------------------------------------------
# English
# ---------------------------------------------------------------------------
EN: dict[str, str] = {
    "common.save": "Save",
    "common.cancel": "Cancel",
    "common.confirm": "Confirm",
    "common.delete": "Delete",
    "common.edit": "Edit",
    "common.done": "Done",
    "common.close": "Close",
    "common.yes": "Yes",
    "common.no": "No",
    "common.ok": "OK",
    "common.search": "Search",
    "common.clear": "Clear",
    "common.export": "Export",
    "common.filter": "Filter",
    "common.reset": "Reset",
    "common.prev_page": "Prev",
    "common.next_page": "Next",
    "common.collapse": "Collapse",
    "common.add": "Add",
    "common.send": "Send",
    "common.execute": "Run",
    "common.logout": "Sign out",
    "common.load": "Load",
    "common.nav": "Menu",
    "common.access": "Enter",
    "common.original": "Original",

    "dialog.yes": "Yes",
    "dialog.no": "No",
    "dialog.cancel": "Cancel",
    "dialog.ok": "OK",
    "dialog.close": "Close",

    "undo": "Undo",
    "undo.confirm": "Confirm undo?",

    "auth.profile_save": "Save changes",
    "auth.login_confirm": "OK",
    "auth.numpad_done": "Done",

    "list.scroll_down": "Down!",
    "list.export_yellow": "Export",
    "export.download": "Download",
    "cmd.run": "Run command",
    "cmd.unlock": "Verify to unlock Confirm",

    "new.toggle_open": "New item",
    "new.toggle_close": "Collapse new",
    "new.save": "Save",
    "batch.submit": "Preview batch",
    "batch.clear": "Clear batch",
    "batch.confirm": "Confirm",

    "card.edit": "Edit",
    "card.expand_detail": "Expand details",
    "card.collapse_detail": "Collapse details",
    "card.collapse": "Collapse",
    "card.save_detail": "Save details",
    "gallery": "Gallery ({count})",
    "gallery.open": "Gallery open",
    "gallery.finish_edit_to_close": "Finish editing to collapse gallery",
    "gallery.edit": "Edit",
    "gallery.collapse": "Collapse gallery",
    "gallery.pick": "Choose images",
    "gallery.camera": "Camera",
    "gallery.delete_title": "Delete",

    "action.stock_in": "Stock in",
    "action.choose_handling": "Choose handling",
    "action.set_price": "Set price",
    "action.me_photo": "Me photo",
    "action.me_photo_done": "Me photo ✓",
    "action.list": "List",
    "action.list_done": "Listed ✓",
    "action.sell": "Sell",
    "action.sell_done": "Sold ✓",
    "action.ship": "Ship",
    "action.ship_done": "Shipped ✓",
    "action.deal": "Close deal",
    "action.deal_done": "Deal ✓",
    "action.hand_xiao_mo": "To Xiao Mo",
    "action.hand_xy": "To xy",
    "action.hand_other": "To other",
    "action.handed_done": "Handed off ✓",
    "action.need_repair": "Needs repair",
    "action.send_repair": "Send to repair",
    "action.repair_done": "Repair done",
    "action.suspend": "Suspend",
    "action.unsuspend": "Unsuspend",
    "action.reset_status": "Reset status",
    "action.return_onway": "Back on the way",
    "action.restore_recycle": "Restore from recycle",
    "action.to_recycle": "To recycle bin",
    "action.to_luxury": "To luxury recycle",
    "onway.delete": "Delete",
    "onway.delete_confirm": "Confirm delete?",

    "backup.online": "Online backup",
    "backup.export": "Export backup",
    "backup.import": "Import backup",
    "backup.by_jin": "Backup by Jin",
    "backup.by_me": "Backup by Me",
    "backup.confirm": "Confirm backup",
    "backup.start_import": "Start import",
    "backup.restore": "Restore this backup",

    "todo.fab": "Todos",
    "todo.add": "Add",
    "todo.submit": "Add",
    "todo.enter": "Open todos",
    "todo.me": "Me’s todo",
    "todo.jin": "Jin’s todo",
    "todo.mark_done": "Done",
    "todo.reopen": "Reopen",
    "todo.delete": "Delete",
    "auth.logout": "Sign out",
    "auth.logout_named": "{name} Sign out",

    "observe.fab": "Quick observe",
    "observe.enter": "Open observe",
    "observe.undo": "Undo",
    "observe.edit": "Edit",
    "observe.collapse": "Collapse",
    "observe.delete": "Delete",
    "agent.send": "Send",
    "agent.execute": "Execute",
    "qg.select_all": "Select all",
    "qg.select_none": "Select none",
    "qg.clear_batch": "Clear batch",
    "qg.tag": "Tag",
    "qg.untag": "Clear tags",
    "qg.confirm": "Confirm to gallery",
}


def catalog_for(locale: str) -> dict[str, str]:
    if locale == "en":
        return EN
    return ZH
