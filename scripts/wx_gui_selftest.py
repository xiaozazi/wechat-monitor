# -*- coding: utf-8 -*-
"""GUI 发送通路自检：坐标校准 + 只给「文件传输助手」发一条测试文字 + 数据库读回核对。

安全边界：只发文件传输助手，不发任何真实联系人；不改微信设置；不写任何密码。
运行：python wx_gui_selftest.py
前提：桌面已解锁、微信主窗口正常显示（非最小化到托盘）。
"""
import sys
import time

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

TARGET = "文件传输助手"
TEXT = "通路自检 %s（自动化通路自检，可忽略）" % time.strftime("%m-%d %H:%M:%S")

from wechatauto import WeChatDB
from wechatauto.guia import WeChatGUI, ScreenOCR


def step(msg):
    print("[STEP] " + str(msg), flush=True)


step("OCR 可用 = %s" % ScreenOCR.available())
db = WeChatDB()
step("account_dir = %s" % getattr(db, "account_dir", None))
hits = db.search_contact(TARGET)
step("目标解析 = %s" % (hits[0]["username"] if hits else "未找到"))

wx = WeChatGUI()
step("main_hwnd = %s render_rect = %s" % (wx.main_hwnd, getattr(wx, "render_rect", None)))

ok = wx.calibrate_layout(save=True)
step("校准 = %s sidebar_ratio=%.3f send_btn=%s" % (
    ok, getattr(wx, "sidebar_ratio", -1), getattr(wx, "send_button_ratio", None)))

rows = wx.get_sessions()
step("会话 OCR = %d 条：%s" % (len(rows), [r.get("name") for r in rows[:6]]))

resp = wx.send_msg(TEXT, TARGET, verify=True)
step("发送返回 = %s" % resp)

time.sleep(2)
msgs = db.get_messages(hits[0]["username"], limit=5) if hits else []
for m in msgs:
    print("   DB %s sender=%s %s" % (
        time.strftime("%H:%M:%S", time.localtime(m.get("create_time") or 0)),
        m.get("sender_id"), (m.get("content") or "")[:40]))
found = any(TEXT in (m.get("content") or "") for m in msgs)
step("读回一致 = %s" % found)
step("DONE")
