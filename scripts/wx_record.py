# -*- coding: utf-8 -*-
"""只发现、不判断：把微信新消息按时间写进队列和日志，判断交给调用方按需处理。

每条记录：谁发的（昵称+wxid）、哪个会话/群、是否 @ 他、精确时间、原文。
输出：queue/inbox-YYYYMMDD.jsonl（追加）、logs/watch-YYYYMMDD.log（一行一条）
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from wx_instant import Watcher, CONF_PATH, STATE_PATH, load_json, save_json, log, body_of  # noqa: E402

QUEUE_DIR = os.path.join(HERE, "queue")
SEQ_FILE = os.path.join(HERE, "state", "seq.txt")
PIDFILE = os.path.join(HERE, "state", "run.pid")
_MUTEX = None


def read_seq():
    try:
        return int(open(SEQ_FILE).read().strip() or 0)
    except Exception:
        return 0


def acquire_lock():
    global _MUTEX
    import ctypes
    kernel32 = ctypes.windll.kernel32
    _MUTEX = kernel32.CreateMutexW(None, False, "WeChatMonitorClean_SingleInstance")
    if kernel32.GetLastError() == 183:
        return False
    try:
        os.makedirs(os.path.dirname(PIDFILE), exist_ok=True)
        with open(PIDFILE, "w") as f:
            f.write(str(os.getpid()))
    except Exception:
        pass
    return True


class Recorder(Watcher):
    def __init__(self, conf, dry=False):
        Watcher.__init__(self, conf, dry)
        self.self_nick = ""
        try:
            info = self.get_db().get_self_info() or {}
            self.self_nick = info.get("nick_name") or info.get("nickname") or info.get("remark") or ""
        except Exception as e:
            log("self info failed: %r" % e)
        self.wxid = getattr(self.get_db(), "wxid", "") or ""
        self.self_remark = ""
        self._names_cache = {}
        self.seq = read_seq()

    def keep(self, u, m):
        if not m:
            return False
        if m.get("is_self") or m.get("is_sender"):
            return False
        if self.wxid and (m.get("sender_username") or "") == self.wxid:
            return False
        t = str(m.get("type") or "")
        if "系统" in t or "撤回" in t:
            return False
        return True

    def _own_names(self, chat_id):
        if chat_id in self._names_cache:
            return self._names_cache[chat_id]
        names = set()
        for n in (self.self_nick, self.self_remark):
            n = (n or "").strip()
            if n and "?" not in n:
                names.add(n)
        try:
            for x in (self.get_db().get_group_members(chat_id) or []):
                if str(x.get("username")) == self.wxid:
                    for k in ("nick_name", "remark"):
                        n = (x.get(k) or "").strip()
                        if n and "?" not in n:
                            names.add(n)
        except Exception:
            pass
        self._names_cache[chat_id] = names
        return names

    def mentions(self, text):
        import re
        toks = []
        for mm in re.finditer("@([^@\u2005\n]{1,30})\u2005", text or ""):
            toks.append(mm.group(1).strip())
        return toks

    def at_me(self, text, m):
        c = text or ""
        if "@所有人" in c or "@全体成员" in c:
            return True, "全体"
        toks = self.mentions(c)
        if not toks:
            return False, ""
        chat = m.get("_chat") or ""
        names = self._own_names(chat) if chat.endswith("@chatroom") else set()
        for t in toks:
            bare = t.strip()
            if bare and names and any(bare == n or bare.startswith(n) or n.startswith(bare) for n in names):
                return True, t
        return False, ",".join(toks)

    def dispatch(self, items):
        os.makedirs(QUEUE_DIR, exist_ok=True)
        path = os.path.join(QUEUE_DIR, "inbox-%s.jsonl" % datetime.now().strftime("%Y%m%d"))
        items = sorted(items, key=lambda x: float(x[1].get("create_time") or 0))
        n = 0
        with open(path, "a", encoding="utf-8") as f:
            for u, m in items:
                self.seq += 1
                ts = m.get("create_time") or 0
                text = body_of(m)
                m["_chat"] = u
                rec = {
                    "seq": self.seq,
                    "at": datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d %H:%M:%S") if ts else "",
                    "detected": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "chat": self.name_of(u),
                    "chat_id": u,
                    "is_group": u.endswith("@chatroom"),
                    "sender": self.name_of(m.get("sender_username") or ""),
                    "sender_id": m.get("sender_username") or "",
                    "at_me": self.at_me(text, m)[0],
                    "mention": self.mentions(text) or (["全体"] if self.at_me(text, m)[0] else []),
                    "type": str(m.get("type") or ""),
                    "text": text[:1000],
                }
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
                log("REC #%d %s %s%s%s：%s" % (
                    rec["seq"], rec["at"], rec["chat"],
                    ("·" + rec["sender"]) if rec["sender"] else "",
                    " [@我]" if rec["at_me"] else "",
                    rec["text"][:70].replace("\n", " ")))
        with open(SEQ_FILE, "w") as f:
            f.write(str(self.seq))
        log("recorded %d -> %s" % (n, os.path.basename(path)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--seconds", type=int, default=0)
    args = ap.parse_args()

    conf = load_json(CONF_PATH, {})
    if not conf:
        print("config.json missing: %s（请先把 config.example.json 复制为项目根目录的 config.json）" % CONF_PATH)
        return 2
    if not args.once and not acquire_lock():
        log("already running, exit")
        return 0
    w = Recorder(conf, dry=args.dry)
    interval = max(1.0, float(conf.get("interval_seconds", 3)))
    log("start(record): interval=%ss self=%s seq=%d ready=%s" % (interval, w.self_nick, w.seq, w.state.get("ready")))
    if args.once:
        log("once done, %d new" % w.run_once())
        return 0
    t0 = time.time()
    while True:
        try:
            items = w.poll()
            if items:
                w.dispatch(items)
            if w.dirty:
                save_json(STATE_PATH, w.state)
                w.dirty = False
        except Exception as e:
            log("round failed: %r" % e)
            w.db = None
        if args.seconds and (time.time() - t0) >= args.seconds:
            log("reached --seconds, exit")
            break
        time.sleep(interval)
    return 0


if __name__ == "__main__":
    sys.exit(main())
