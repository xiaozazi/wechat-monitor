# -*- coding: utf-8 -*-
"""微信新消息秒级监听 -> 手机提醒。

只读：只查微信本地数据库（session.db / message_*.db），不回复、不改设置、不动通讯录。
通道可插拔：log（只记录，安全默认）/ filehelper（微信自提醒）/ serverchan / pushplus / webhook。

用法：
  python wx_instant.py --once        建基线，把当前所有会话的时间点记住，不推送
  python wx_instant.py               常驻，默认 3 秒一轮
  python wx_instant.py --dry         强制用 log 通道，不对外发任何东西
  python wx_instant.py --seconds 30  跑 30 秒后自己退出（测试用）
"""
import argparse
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
CONF_PATH = os.path.join(ROOT, "config.json")  # 项目根目录的 config.json
STATE_PATH = os.path.join(BASE, "state", "state.json")
LOG_DIR = os.path.join(BASE, "logs")

NOISE_PREFIX = (
    "gh_", "brandsessionholder", "brandservicesessionholder", "filehelper",
    "weixin", "floatbottle", "medianote", "qqmail", "fmessage", "newsapp",
    "notifymessage", "@app",
)


def _ensure_stdout():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def log(msg):
    line = "%s %s" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg)
    try:
        print(line, flush=True)
    except Exception:
        pass
    try:
        os.makedirs(LOG_DIR, exist_ok=True)
        p = os.path.join(LOG_DIR, "watch-%s.log" % datetime.now().strftime("%Y%m%d"))
        with open(p, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False)
        os.replace(tmp, path)
    except Exception as e:
        log("state save failed: %r" % e)


def is_noise(username):
    return any(username.startswith(p) for p in NOISE_PREFIX)


def _http_form(url, fields, timeout=10):
    data = urllib.parse.urlencode(fields).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _http_json(url, obj, timeout=10):
    data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


class LogChannel(object):
    name = "log"

    def send(self, title, body):
        log("[DRY] %s | %s" % (title, body.replace("\n", " / ")))
        return True, "logged"


class FileHelperChannel(object):
    """用本机微信给自己（文件传输助手）发一条提醒。需要微信已登录且窗口可恢复。"""
    name = "filehelper"

    def __init__(self, opts):
        self.target = opts.get("target") or "文件传输助手"
        self.ui = None

    def _ensure(self):
        if self.ui is None:
            from wechatauto.sender import WeChatUI
            self.ui = WeChatUI()
        return self.ui

    def send(self, title, body):
        try:
            ui = self._ensure()
            ui.send_to(self.target, (title + "\n" + body).strip())
            return True, "sent"
        except Exception as e:
            self.ui = None
            return False, repr(e)


class ServerChanChannel(object):
    name = "serverchan"

    def __init__(self, opts):
        self.key = (opts.get("sendkey") or "").strip()

    def send(self, title, body):
        if not self.key:
            return False, "sendkey empty"
        raw = _http_form("https://sctapi.ftqq.com/%s.send" % self.key, {"title": title, "desp": body})
        try:
            r = json.loads(raw)
        except Exception:
            return False, raw[:200]
        return (r.get("code") == 0), raw[:200]


class PushPlusChannel(object):
    name = "pushplus"

    def __init__(self, opts):
        self.token = (opts.get("token") or "").strip()

    def send(self, title, body):
        if not self.token:
            return False, "token empty"
        raw = _http_json("https://www.pushplus.plus/send",
                         {"token": self.token, "title": title, "content": body, "template": "txt"})
        try:
            r = json.loads(raw)
        except Exception:
            return False, raw[:200]
        return (r.get("code") == 200), raw[:200]


class WebhookChannel(object):
    """任何接受 JSON POST 的机器人：企业微信/飞书/钉钉群机器人、ntfy 等。"""
    name = "webhook"

    def __init__(self, opts):
        self.url = (opts.get("url") or "").strip()
        self.kind = (opts.get("kind") or "generic").strip()

    def send(self, title, body):
        if not self.url:
            return False, "url empty"
        text = title + "\n" + body
        if self.kind == "wecom":
            raw = _http_json(self.url, {"msgtype": "text", "text": {"content": text}})
        elif self.kind == "feishu":
            raw = _http_json(self.url, {"msg_type": "text", "content": {"text": text}})
        elif self.kind == "dingtalk":
            raw = _http_json(self.url, {"msgtype": "text", "text": {"content": text}})
        else:
            raw = _http_json(self.url, {"title": title, "content": body})
        flat = raw.replace(" ", "")
        ok = ("errcode" not in flat) or ('"errcode":0' in flat) or ('"StatusCode":0' in flat) or ('"code":0' in flat)
        return ok, raw[:200]


def build_channel(conf, dry=False):
    if dry:
        return LogChannel()
    name = (conf.get("channel") or "log").lower()
    opts = (conf.get("channel_options") or {}).get(name) or {}
    if name == "filehelper":
        return FileHelperChannel(opts)
    if name == "serverchan":
        return ServerChanChannel(opts)
    if name == "pushplus":
        return PushPlusChannel(opts)
    if name == "webhook":
        return WebhookChannel(opts)
    return LogChannel()


def parse_hm(s, default):
    try:
        h, m = s.split(":")
        return int(h) * 60 + int(m)
    except Exception:
        return default


def in_quiet(conf, now=None):
    q = conf.get("quiet_hours") or {}
    if not q.get("enabled"):
        return False
    now = now or datetime.now()
    cur = now.hour * 60 + now.minute
    s = parse_hm(q.get("start", "22:30"), 22 * 60 + 30)
    e = parse_hm(q.get("end", "07:00"), 7 * 60)
    if s > e:
        return cur >= s or cur < e
    return s <= cur < e


def body_of(m):
    c = m.get("content") or ""
    sender = m.get("sender_username") or ""
    if sender and c.startswith(sender + ":"):
        c = c[len(sender) + 1:].lstrip("\n").lstrip(":").strip()
    if c.startswith("<msg") or "<appmsg" in c[:200]:
        import re
        mt = re.search(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", c, re.S)
        title = mt.group(1).strip() if mt else ""
        low = c.lower()
        if "<img" in low:
            return "[图片]"
        if "<voip" in low or "<voices" in low:
            return "[语音]"
        if "<video" in low:
            return "[视频]"
        return ("[%s] %s" % (m.get("type") or "卡片", title)).strip()
    return c.replace("\r", "").strip()


class Watcher(object):
    def __init__(self, conf, dry=False):
        self.conf = conf
        self.dry = dry
        self.state = load_json(STATE_PATH, {"ready": False, "chats": {}, "names": {}, "pending": []})
        self.state.setdefault("pending", [])
        self.channel = build_channel(conf, dry)
        self.db = None
        self.db_time = 0.0
        self.dirty = False
        self.last_beat = 0.0

    def get_db(self):
        recycle = float(self.conf.get("db_recycle_seconds", 600))
        if self.db is None or (time.time() - self.db_time) > recycle:
            from wechatauto import WeChatDB
            self.db = WeChatDB()
            self.db_time = time.time()
        return self.db

    def name_of(self, u):
        if not u:
            return ""
        names = self.state["names"]
        if u not in names:
            try:
                names[u] = self.get_db().get_nickname(u) or u
            except Exception:
                names[u] = u
            self.dirty = True
        return names[u]

    def keep(self, u, m):
        if not m:
            return False
        if m.get("is_self") or m.get("is_sender"):
            return False
        t = str(m.get("type") or "")
        if "系统" in t or "撤回" in t:
            return False
        flt = self.conf.get("filter") or {}
        if u in (flt.get("mute_chats") or []):
            return False
        body = body_of(m)
        if not body or body in ("好的", "收到", "ok", "OK"):
            return False
        for kw in (flt.get("mute_keywords") or []):
            if kw and kw in body:
                return False
        return True

    def poll(self):
        t0 = time.time()
        db = self.get_db()
        sessions = db.get_sessions(limit=500) or []
        fresh = []
        ready = bool(self.state.get("ready"))
        for s in sessions:
            u = s.get("username") or ""
            if not u or is_noise(u):
                continue
            lt = int(s.get("last_time") or 0)
            prev = self.state["chats"].get(u)
            if prev is None:
                self.state["chats"][u] = lt
                self.dirty = True
                continue
            if lt <= prev:
                continue
            try:
                msgs = db.get_messages(u, limit=25) or []
            except Exception as e:
                log("read chat failed %s: %r" % (u, e))
                continue
            new = [m for m in msgs if (m.get("create_time") or 0) > prev]
            new.sort(key=lambda m: m.get("create_time") or 0)
            self.state["chats"][u] = max([lt] + [(m.get("create_time") or 0) for m in new])
            self.dirty = True
            for m in new:
                if not self.keep(u, m):
                    continue
                fresh.append((u, m))
        if not ready:
            self.state["ready"] = True
            self.dirty = True
            if fresh:
                log("baseline: %d sessions, %d historical messages ignored" % (len(sessions), len(fresh)))
            fresh = []
        cost = int((time.time() - t0) * 1000)
        if time.time() - self.last_beat > 60:
            self.last_beat = time.time()
            log("heartbeat: %d sessions, poll %d ms" % (len(sessions), cost))
        return fresh

    def render(self, items):
        limit = int(self.conf.get("max_items_per_push", 8))
        lines = []
        for u, m in items[:limit]:
            ts = m.get("create_time") or 0
            try:
                hhmm = datetime.fromtimestamp(float(ts)).strftime("%H:%M:%S")
            except Exception:
                hhmm = "--:--:--"
            if u.endswith("@chatroom"):
                who = "%s·%s" % (self.name_of(u), self.name_of(m.get("sender_username") or ""))
            else:
                who = self.name_of(u)
            text = body_of(m)[:120].replace("\n", " ")
            lines.append("%s %s：%s" % (hhmm, who, text))
        if len(items) > limit:
            lines.append("……还有 %d 条" % (len(items) - limit))
        return "\n".join(lines)

    def dispatch(self, items):
        title = "微信新消息 %d 条" % len(items)
        body = self.render(items)
        if in_quiet(self.conf):
            self.state["pending"].extend([self.render([i]) for i in items])
            self.dirty = True
            log("quiet hours, %d messages held" % len(items))
            return
        if self.state["pending"]:
            body = "\n".join(self.state["pending"] + [body])
            self.state["pending"] = []
            self.dirty = True
            title = "微信新消息（含夜间暂存）"
        ok, detail = False, ""
        for attempt in range(3):
            try:
                ok, detail = self.channel.send(title, body)
            except Exception as e:
                ok, detail = False, repr(e)
            if ok:
                break
            time.sleep(1.5)
        delay = time.time() - max([(m.get("create_time") or 0) for _, m in items] or [time.time()])
        log("push %d via %s -> %s (%s), lag %.1fs" % (len(items), self.channel.name, "OK" if ok else "FAIL", detail, delay))
        if not ok:
            self.state.setdefault("failed", []).extend([self.render([i]) for i in items])
            self.dirty = True

    def run_once(self):
        items = self.poll()
        if items:
            self.dispatch(items)
        if self.dirty:
            save_json(STATE_PATH, self.state)
            self.dirty = False
        return len(items)


def main():
    _ensure_stdout()
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--seconds", type=int, default=0)
    args = ap.parse_args()

    conf = load_json(CONF_PATH, {})
    if not conf:
        print("config.json missing: %s（请先把 config.example.json 复制为项目根目录的 config.json）" % CONF_PATH)
        return 2
    w = Watcher(conf, dry=args.dry)
    interval = max(1.0, float(conf.get("interval_seconds", 3)))
    burst = max(0.0, float(conf.get("burst_seconds", 2)))
    log("start: interval=%ss burst=%ss channel=%s dry=%s baseline_ready=%s" %
        (interval, burst, w.channel.name, args.dry, w.state.get("ready")))
    t0 = time.time()
    if args.once:
        try:
            n = w.run_once()
            log("once done, %d new" % n)
        except Exception as e:
            log("once failed: %r" % e)
            return 1
        return 0
    while True:
        try:
            items = w.poll()
            if items:
                time.sleep(burst)
                try:
                    items += w.poll()
                except Exception as e:
                    log("burst poll failed: %r" % e)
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
