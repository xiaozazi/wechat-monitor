# -*- coding: utf-8 -*-
"""只读：导出指定时间点之后的微信新消息（JSON 到 stdout）。"""
import json, sys
from datetime import datetime
from wechatauto import WeChatDB

if len(sys.argv) < 2:
    raise SystemExit("用法: python wx_read_since.py \"YYYY-MM-DD HH:MM:SS\"")
SINCE = sys.argv[1]
since_ts = datetime.strptime(SINCE, "%Y-%m-%d %H:%M:%S").timestamp()

NOISE_PREFIX = ("gh_", "brandsessionholder", "brandservicesessionholder",
                "filehelper", "weixin", "floatbottle", "medianote", "qqmail",
                "fmessage", "newsapp", "notifymessage", "@app")

def is_noise(u):
    return any(u.startswith(p) for p in NOISE_PREFIX)

db = WeChatDB()
sessions = db.get_sessions()
names = {}

def name_of(u):
    if not u:
        return ""
    if u not in names:
        try:
            names[u] = db.get_nickname(u) or u
        except Exception:
            names[u] = u
    return names[u]

out = []
noise = []
for s in sessions:
    u = s.get("username") or ""
    lt = s.get("last_time") or 0
    if not u:
        continue
    if lt and lt < since_ts:
        continue
    if is_noise(u):
        noise.append({"name": name_of(u), "last_time": str(lt)})
        continue
    try:
        msgs = db.get_messages(u, limit=60) or []
    except Exception as e:
        out.append({"username": u, "name": name_of(u), "error": str(e)})
        continue
    new = []
    for m in msgs:
        ct = m.get("create_time") or 0
        if not ct or ct < since_ts:
            continue
        content = m.get("content") or ""
        su = m.get("sender_username") or ""
        if su and content.startswith(su + ":"):
            content = content[len(su) + 1:].lstrip("\n")
        is_self = m.get("is_self")
        if is_self is None:
            is_self = m.get("is_sender")
        new.append({
            "t": datetime.fromtimestamp(ct).strftime("%Y-%m-%d %H:%M:%S"),
            "sender": name_of(su) if su else "",
            "self": bool(is_self),
            "type": m.get("type"),
            "content": content[:1200],
        })
    if new:
        new.sort(key=lambda x: x["t"])
        out.append({
            "username": u,
            "name": name_of(u),
            "is_group": u.endswith("@chatroom"),
            "unread": s.get("unread"),
            "msgs": new,
        })

print("=== NOW:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
print("=== SINCE:", SINCE, "sessions:", len(sessions), "active:", len(out), "noise:", len(noise))
print(json.dumps(out, ensure_ascii=False, indent=1))
