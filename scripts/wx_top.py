# -*- coding: utf-8 -*-
from datetime import datetime
from wechatauto import WeChatDB
db = WeChatDB()
ss = db.get_sessions()
rows = []
for s in ss:
    u = s.get("username") or ""
    lt = s.get("last_time") or 0
    try:
        nm = db.get_nickname(u) or u
    except Exception:
        nm = u
    rows.append((lt, u, nm, s.get("unread"), (s.get("summary") or "")[:60]))
rows.sort(reverse=True)
print("NOW:", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
for lt, u, nm, un, sm in rows[:12]:
    t = datetime.fromtimestamp(lt).strftime("%Y-%m-%d %H:%M:%S") if lt else "-"
    print(f"{t} | {nm} | {u} | unread={un} | {sm}")
