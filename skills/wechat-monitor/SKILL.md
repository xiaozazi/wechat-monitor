---
name: wechat-monitor
description: 在 Windows 微信 PC 4.x 上只读发现新消息、维护本地队列并按时间窗导出。用户要求监测微信、读取新消息或导出聊天记录时使用。
metadata:
  today:
    layer: workflow
    risk: medium
    mutatesState: true
    version: 1.0.0-clean
---

# 微信本地监测

默认只读微信本地数据，只写项目内队列、日志和状态；不调用模型、不推送、不发送微信消息。

1. 先确认用户有权访问该账号与电脑，并说明第三方读库依赖的版本适配风险。
2. 复制示例配置，保持 `channel=log`；先用 `scripts/wx_record.py --once --dry` 建基线。
3. 用 `scripts/wx_queue_read.py --json` 读取；只有确认处理完成后才加 `--ack`。
4. 时间窗回顾使用 `wx_read_since.py`、`wx_dump_window.py` 或 `wx_recent.py`。
5. 队列、日志、状态、导出与真实配置均不得公开。需要外发摘要时，先由用户确认范围并去除账号 ID、联系人、正文和其他敏感字段。
6. 不追求秒级轮询，不使用群发或自动回复；发现读取异常时停止并报告，不盲目改库。
