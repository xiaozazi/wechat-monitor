# -*- coding: utf-8 -*-
import json, sys, os
from datetime import datetime
from wechatauto import WeChatDB

SINCE = sys.argv[1]
since_ts = datetime.strptime(SINCE, "%Y-%m-%d %H:%M:%S").timestamp()
UNTIL = datetime.strptime(sys.argv[2], "%Y-%m-%d %H:%M:%S").timestamp() if len(sys.argv) > 2 else 9e12

db = WeChatDB()
sessions = db.get_sessions()
names = {}
def name_of(u):
    if not u: return ""
    if u not in names:
        try: names[u] = db.get_nickname(u) or u
        except Exception: names[u] = u
    return names[u]

out = []
for s in sessions:
    u = s.get("username") or ""
    lt = s.get("last_time") or 0
    if not u or not lt or lt < since_ts:
        continue
    rec = {"u": u, "name": name_of(u), "grp": u.endswith("@chatroom"), "unread": s.get("unread"), "msgs": []}
    try:
        msgs = db.get_messages(u, limit=40) or []
    except Exception as e:
        rec["err"] = str(e)
        out.append(rec); continue
    for m in msgs:
        ct = m.get("create_time") or 0
        if not ct or ct < since_ts or ct > UNTIL:
            continue
        content = m.get("content") or ""
        su = m.get("sender_username") or ""
        if su and content.startswith(su + ":"):
            content = content[len(su)+1:].lstrip("\n")
        is_self = m.get("is_self")
        if is_self is None: is_self = m.get("is_sender")
        rec["msgs"].append({"t": datetime.fromtimestamp(ct).strftime("%H:%M:%S"),
                            "s": name_of(su) if su else "", "self": bool(is_self),
                            "ty": m.get("type"), "c": content[:600]})
    if rec["msgs"]:
        rec["msgs"].sort(key=lambda x: x["t"])
        out.append(rec)
out.sort(key=lambda r: max([m["t"] for m in r["msgs"]]) if r["msgs"] else "0", reverse=True)
os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "out"), exist_ok=True)
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "out", "win.json"), "w", encoding="utf-8") as f:
    json.dump({"now": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "since": SINCE, "sessions": len(sessions), "active": len(out), "data": out}, f, ensure_ascii=False, indent=1)
print("OK sessions=%d active=%d" % (len(sessions), len(out)))
