# -*- coding: utf-8 -*-
"""只读导出：最近 N 天有活动的微信会话与消息，供「有什么要注意」类分析。

不发送任何消息、不修改微信数据。输出两部分：
  - 当前目录下 wx_recent.json（完整消息，供 wx_show.py 读取）
  - 控制台会话一览（末条时间、单聊/群、消息数、末条摘要）

用法:
  python wx_recent.py            # 最近 3 天
  python wx_recent.py 7          # 最近 7 天

注意: 微信正在写库时会打印「WAL 合并失败」告警，属正常现象，不影响读取。
"""
import json
import os
import sys
import time
from datetime import datetime

from wechatauto import WeChatDB
from wx_instant import body_of

DAYS = int(sys.argv[1]) if len(sys.argv) > 1 else 3
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "exports", "wx_recent.json")
PER_CHAT_LIMIT = 40          # 每个会话最多取多少条
BODY_CLIP = 600              # 单条正文截断长度

# 不是人发的会话：公众号、服务号、品牌号、系统号、文件传输助手
NOISE_PREFIX = ("gh_", "brandsessionholder", "brandservicesessionholder",
                "filehelper", "weixin", "floatbottle", "medianote", "qqmail",
                "fmessage", "newsapp", "notifymessage", "@app")


def is_noise(u):
    return any(u.startswith(p) for p in NOISE_PREFIX)


def main():
    db = WeChatDB()
    sessions = db.get_sessions()
    cutoff = time.time() - DAYS * 86400

    names = {}

    def name_of(u):
        """昵称缓存：get_sessions 不返回昵称，必须单独查，同一个只查一次。"""
        if not u:
            return ""
        if u not in names:
            try:
                names[u] = db.get_nickname(u) or u
            except Exception:
                names[u] = u
        return names[u]

    chats, skipped = [], 0
    for s in sessions:
        u = s.get("username") or ""
        lt = s.get("last_time") or 0
        if not u or is_noise(u) or lt < cutoff:
            skipped += 1
            continue
        try:
            msgs = db.get_messages(u, limit=PER_CHAT_LIMIT) or []
        except Exception as e:
            print(f"[WARN] 读 {u} 失败: {type(e).__name__}: {e}", file=sys.stderr)
            continue
        rows = []
        for m in msgs:
            t = m.get("create_time") or 0
            if t < cutoff:
                continue
            sender = m.get("sender_username") or ""
            rows.append({
                "t": t,
                "ts": datetime.fromtimestamp(float(t)).strftime("%m-%d %H:%M"),
                "type": str(m.get("type") or ""),
                "sender": sender,
                "sender_name": name_of(sender),
                "is_self": bool(m.get("is_self") or m.get("is_sender") or False),
                "content": body_of(m)[:BODY_CLIP],
            })
        rows.sort(key=lambda r: r["t"] or 0)
        chats.append({
            "username": u,
            "chat_name": name_of(u),
            "is_group": u.endswith("@chatroom"),
            "unread": s.get("unread") or 0,
            "last_time": lt,
            "last_time_str": datetime.fromtimestamp(lt).strftime("%m-%d %H:%M") if lt else "",
            "last_sender": s.get("last_sender") or "",
            "summary": s.get("summary") or "",
            "msgs": rows,
        })

    chats.sort(key=lambda c: c["last_time"], reverse=True)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump({"days": DAYS,
                   "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                   "chats": chats}, f, ensure_ascii=False, indent=1)

    total = sum(len(c["msgs"]) for c in chats)
    print(f"导出完成：{len(chats)} 个会话（跳过 {skipped} 个噪音/过期），共 {total} 条消息 → {OUT}")
    print("--- 会话一览（按最后活动倒序，* 为有未读）---")
    for c in chats:
        tag = "群" if c["is_group"] else "单"
        star = "*" if c["unread"] else " "
        print(f"{star}{c['last_time_str']} [{tag}] {c['chat_name'][:24]:24} "
              f"消息{len(c['msgs']):3}条  末条:{c['summary'][:30]}")


if __name__ == "__main__":
    main()
