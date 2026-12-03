# -*- coding: utf-8 -*-
"""微信 4.x（实测 4.1.15.56）发送文件：绕开 UIA，走剪贴板粘贴。

为什么不用 wechatauto-replica 的 quick_send_file：微信 4.1.15 的 mmui::ChatMessagePage
内部不物化控件，库的「输入框探测」必然失败，返回「文件已操作发送，但数据库未确认」。

流程：CF_HDROP 放剪贴板 → 最大化并置顶微信 → 点输入框（按窗口矩形动态算） →
Ctrl+V → 截图留证 → 可选回车发送。最后自己回读数据库核对。

用法：
  python wechat_send_file_clipboard.py 文件路径 [--send]
前提：微信已登录，且当前会话就是要发送的目标会话（本脚本不切会话）。
"""
import argparse
from pathlib import Path
import struct
import sys
import time

import psutil
import pyautogui
import win32clipboard
import win32con
import win32gui
import win32process


def find_wechat_hwnd():
    """微信 4.x 关窗口只是隐藏，标题固定为「微信」。"""
    pids = {p.info["pid"] for p in psutil.process_iter(["pid", "name"])
            if p.info["name"] and p.info["name"].lower() == "weixin.exe"}
    found = []

    def cb(hwnd, _):
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            return
        if pid in pids and win32gui.GetWindowText(hwnd) == "微信":
            found.append(hwnd)

    win32gui.EnumWindows(cb, None)
    if not found:
        sys.exit("没找到微信主窗口，确认微信已登录")
    return found[0]


def set_clipboard_files(paths):
    """CF_HDROP，等同于在资源管理器里 Ctrl+C 选中的文件。"""
    files = b"".join(p.encode("utf-16le") + b"\x00\x00" for p in paths) + b"\x00\x00"
    dropfiles = struct.pack("<IiiiI", 20, 0, 0, 0, 1)  # pFiles, pt.x, pt.y, fNC, fWide
    win32clipboard.OpenClipboard()
    win32clipboard.EmptyClipboard()
    win32clipboard.SetClipboardData(win32clipboard.CF_HDROP, dropfiles + files)
    win32clipboard.CloseClipboard()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--send", action="store_true", help="确认粘贴成功后按回车发送")
    ap.add_argument("--shot", default=str(Path(__file__).resolve().parent / "out" / "wx_send.png"))
    args = ap.parse_args()
    Path(args.shot).parent.mkdir(parents=True, exist_ok=True)

    hwnd = find_wechat_hwnd()
    win32gui.ShowWindow(hwnd, win32con.SW_SHOW)
    win32gui.ShowWindow(hwnd, win32con.SW_MAXIMIZE)
    win32gui.SetWindowPos(hwnd, win32con.HWND_TOPMOST, 0, 0, 0, 0,
                          win32con.SWP_NOMOVE | win32con.SWP_NOSIZE | win32con.SWP_SHOWWINDOW)
    try:
        win32gui.SetForegroundWindow(hwnd)
    except Exception as e:
        print("前台锁定（可忽略）:", e)
    time.sleep(1.5)

    l, t, r, b = win32gui.GetWindowRect(hwnd)
    print("窗口:", (l, t, r, b), "尺寸:", r - l, "x", b - t)
    if (r - l) < 1500:
        sys.exit("窗口没最大化，坐标不可信，中止")

    # 输入框：右侧聊天区下方、工具栏上方
    ix, iy = int(l + (r - l) * 0.60), int(b - 110)
    print("点击输入框:", (ix, iy))

    set_clipboard_files([args.path])
    pyautogui.click(ix, iy)
    time.sleep(0.9)
    pyautogui.hotkey("ctrl", "v")
    time.sleep(3.0)
    pyautogui.screenshot(args.shot)
    print("截图:", args.shot, "（自行确认附件卡片已出现在输入框）")

    if args.send:
        pyautogui.press("enter")
        print("已回车，等上传…")
        time.sleep(10)
        pyautogui.screenshot(args.shot.replace(".png", "_sent.png"))
        print("发送后截图:", args.shot.replace(".png", "_sent.png"))

    try:
        win32gui.SetWindowPos(hwnd, win32con.HWND_NOTOPMOST, 0, 0, 0, 0,
                              win32con.SWP_NOMOVE | win32con.SWP_NOSIZE)
    except Exception:
        pass


if __name__ == "__main__":
    main()
