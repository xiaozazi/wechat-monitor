# -*- coding: utf-8 -*-
"""把 wx_recent.py 导出的会话按时间线打印成可读文本，供阅读/分析。

用法:
  python wx_show.py 示例联系人 示例群聊      # 只看名字含这些关键词的会话
  python wx_show.py                  # 全部（输出会很长，慎用）

一次别选太多会话——两到五个一组，分批看。
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "exports", "wx_recent.json")
MAX_BODY = 220

# XML 消息（图片/语音/视频/卡片）从中提标题，否则整段 XML 会灌爆输出
TITLE_RE = re.compile(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", re.S)


def show(chat):
    tag = "群" if chat["is_group"] else "单"
    unread = f" 未读{chat['unread']}" if chat.get("unread") else ""
    print(f"\n===== [{tag}] {chat['chat_name']} ({chat['username']}) "
          f"末条 {chat['last_time_str']}{unread} =====")
    for m in chat["msgs"]:
        who = "我" if m["is_self"] else (m["sender_name"] or m["sender"] or "?")
        body = (m["content"] or "").replace("\r", "")
        if body.startswith("<msg") or "<appmsg" in body[:200] or "<sysmsg" in body[:200]:
            t = TITLE_RE.search(body)
            if "<sysmsg" in body[:200]:
                body = "[系统消息]"
            else:
                body = f"[{m['type'] or '卡片'}] {t.group(1).strip()[:80] if t else ''}"
        body = " ".join(body.split())[:MAX_BODY]
        print(f"  {m['ts']} {who}: {body}")


def main():
    keys = sys.argv[1:]
    with open(SRC, encoding="utf-8") as f:
        data = json.load(f)
    print(f"导出时间 {data['exported_at']}，范围 {data['days']} 天，"
          f"{len(data['chats'])} 个会话")
    hit = 0
    for chat in data["chats"]:
        if keys and not any(k in chat["chat_name"] or k in chat["username"] for k in keys):
            continue
        show(chat)
        hit += 1
    if keys and not hit:
        print(f"没有名字匹配 {'/'.join(keys)} 的会话")


if __name__ == "__main__":
    main()
