# -*- coding: utf-8 -*-
"""读新消息队列（供调用方读取）。

  python wx_queue_read.py              # 输出上次读完之后的新记录（文本行）
  python wx_queue_read.py --json       # 同上，输出完整 JSON 行
  python wx_queue_read.py --ack        # 把游标推进到当前最大 seq（表示已读过）
  python wx_queue_read.py --limit 500  # 单次最多几条
  python wx_queue_read.py --since 0    # 指定起始 seq（不看游标）
"""
import argparse
import glob
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
QUEUE = os.path.join(HERE, "queue")
CUR = os.path.join(HERE, "state", "queue_cursor.txt")


def read_cursor():
    try:
        return int(open(CUR).read().strip() or 0)
    except Exception:
        return 0


def load(cur, limit):
    out = []
    for p in sorted(glob.glob(os.path.join(QUEUE, "inbox-*.jsonl"))):
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except Exception:
                        continue
                    if rec.get("seq", 0) > cur:
                        out.append(rec)
                        if len(out) >= limit:
                            return out
        except Exception:
            continue
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--ack", action="store_true")
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--since", type=int, default=-1)
    args = ap.parse_args()
    cur = read_cursor() if args.since < 0 else args.since
    recs = load(cur, args.limit)
    for r in recs:
        if args.json:
            print(json.dumps(r, ensure_ascii=False))
        else:
            who = r.get("sender") or "?"
            sid = r.get("sender_id") or ""
            tag = "[@我]" if r.get("at_me") else ""
            print("#%s %s 【%s】%s%s: %s" % (r.get("seq"), r.get("at"), r.get("chat"), who,
                                            ("(" + sid + ")") if sid else "", tag, r.get("text")))
    if args.ack and recs:
        top = max(r.get("seq", 0) for r in recs)
        os.makedirs(os.path.dirname(CUR), exist_ok=True)
        with open(CUR, "w") as f:
            f.write(str(top))
        print("# ack -> %d (%d 条)" % (top, len(recs)))
    else:
        print("# %d 条待读（游标 %d）" % (len(recs), cur))
    return 0


if __name__ == "__main__":
    sys.exit(main())
